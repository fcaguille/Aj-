"""API de la Súper App de seguimiento audiovisual."""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from .config import JELLYFIN_API_KEY, TMDB_API_KEY, jellyfin_auth_headers
from .database import get_connection, initialize_database, row_to_work, utc_now
from .metadata_fetcher import search_metadata
from .recommender import recommend
from .saga_resolver import (
    advance_saga, normalize_title, reorder_saga, saga_snapshot,
    set_absolute_position, suggest_sagas,
)

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

@asynccontextmanager
async def lifespan(application: FastAPI):
    initialize_database()
    yield


app = FastAPI(
    title="Media Super App", version="1.0.0",
    description="Biblioteca personal de series, películas y sagas", lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class WorkCreate(BaseModel):
    title: str = Field(min_length=1, max_length=220)
    original_title: str = ""
    kind: str = "series"
    status: str = "planned"
    total_units: int = Field(default=1, ge=1, le=10000)
    current_unit: int = Field(default=1, ge=1, le=10000)
    unit_duration_minutes: float = Field(default=24, ge=0, le=1000)
    pause_seconds: int = Field(default=0, ge=0)
    rating: float | None = None
    rating_tag: str = ""
    synopsis: str = ""
    poster_url: str = ""
    genres: list[str] = Field(default_factory=list)
    moods: list[str] = Field(default_factory=list)
    saga_id: int | None = None
    order_index: int | None = Field(default=None, ge=1)
    source: str = "manual"
    external_id: str = ""
    jellyfin_item_id: str = ""
    favorite: bool = False

    @field_validator("kind")
    @classmethod
    def validate_kind(cls, value: str) -> str:
        if value not in {"series", "season", "movie", "ova", "special"}:
            raise ValueError("Tipo de obra no válido")
        return value

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        if value not in {"watching", "completed", "dropped", "planned"}:
            raise ValueError("Estado no válido")
        return value

    @field_validator("rating")
    @classmethod
    def validate_rating(cls, value: float | None) -> float | None:
        if value is not None and (value < 1 or value > 10 or abs(value * 2 - round(value * 2)) > 0.0001):
            raise ValueError("La nota debe estar entre 1 y 10 en incrementos de 0.5")
        return value


class WorkUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=220)
    original_title: str | None = None
    kind: str | None = None
    status: str | None = None
    total_units: int | None = Field(default=None, ge=1, le=10000)
    current_unit: int | None = Field(default=None, ge=1, le=10000)
    unit_duration_minutes: float | None = Field(default=None, ge=0, le=1000)
    pause_seconds: int | None = Field(default=None, ge=0)
    rating: float | None = None
    rating_tag: str | None = None
    synopsis: str | None = None
    poster_url: str | None = None
    genres: list[str] | None = None
    moods: list[str] | None = None
    saga_id: int | None = None
    order_index: int | None = Field(default=None, ge=1)
    favorite: bool | None = None

    @field_validator("kind")
    @classmethod
    def validate_update_kind(cls, value: str | None) -> str | None:
        if value not in {"series", "season", "movie", "ova", "special"}:
            raise ValueError("Tipo de obra no válido")
        return value

    @field_validator("status")
    @classmethod
    def validate_update_status(cls, value: str | None) -> str | None:
        if value not in {"watching", "completed", "dropped", "planned"}:
            raise ValueError("Estado no válido")
        return value

    @field_validator("rating")
    @classmethod
    def validate_rating(cls, value: float | None) -> float | None:
        if value is not None and (value < 1 or value > 10 or abs(value * 2 - round(value * 2)) > 0.0001):
            raise ValueError("La nota debe estar entre 1 y 10 en incrementos de 0.5")
        return value


class SagaCreate(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    description: str = ""


class AbsolutePosition(BaseModel):
    absolute_unit: int = Field(ge=1)


class ReorderRequest(BaseModel):
    ordered_work_ids: list[int]


class PauseUpdate(BaseModel):
    pause_time: str | None = None
    pause_seconds: int | None = Field(default=None, ge=0)


def _parse_pause_time(value: str) -> int:
    value = value.strip()
    if not value:
        return 0
    if re.fullmatch(r"\d+(?:\.\d+)?", value):
        return max(0, int(float(value) * 60))
    parts = value.split(":")
    if len(parts) not in (2, 3) or not all(part.isdigit() for part in parts):
        raise ValueError("Usa HH:MM:SS, MM:SS o minutos")
    numbers = [int(part) for part in parts]
    if len(numbers) == 2:
        minutes, seconds = numbers
        hours = 0
    else:
        hours, minutes, seconds = numbers
    if minutes > 59 or seconds > 59:
        raise ValueError("Los minutos y segundos deben estar entre 00 y 59")
    return hours * 3600 + minutes * 60 + seconds


def _serialize_work(row: sqlite3.Row | dict) -> dict:
    work = row_to_work(row) if isinstance(row, sqlite3.Row) else dict(row)
    return work


def _get_work(conn: sqlite3.Connection, work_id: int) -> sqlite3.Row:
    row = conn.execute(
        """SELECT w.*, s.name AS saga_name FROM works w
           LEFT JOIN sagas s ON s.id=w.saga_id WHERE w.id=?""", (work_id,)
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Obra no encontrada")
    return row


def _saga_json(conn: sqlite3.Connection, saga_id: int) -> dict:
    try:
        snapshot = saga_snapshot(conn, saga_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    entries = []
    for row in snapshot.pop("entries"):
        entries.append(_serialize_work(row))
    snapshot["entries"] = entries
    return snapshot



@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/jellyfin/images/{item_id}")
async def jellyfin_image(item_id: str) -> Response:
    """Proxy de carátulas para mantener la API key de Jellyfin fuera del navegador."""
    from .config import JELLYFIN_API_KEY, JELLYFIN_URL, jellyfin_auth_headers
    if not JELLYFIN_API_KEY:
        raise HTTPException(status_code=404, detail="Jellyfin no está configurado")
    try:
        async with httpx.AsyncClient(timeout=12.0, headers=jellyfin_auth_headers()) as client:
            upstream = await client.get(f"{JELLYFIN_URL}/Items/{item_id}/Images/Primary", params={"maxHeight": 600})
        if not upstream.is_success:
            raise HTTPException(status_code=upstream.status_code, detail="Jellyfin no pudo entregar la carátula")
        content_type = upstream.headers.get("content-type", "image/jpeg")
        return Response(content=upstream.content, media_type=content_type, headers={"Cache-Control": "private, max-age=3600"})
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="No se pudo obtener la carátula desde Jellyfin") from exc


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "app": "Media Super App"}


@app.get("/api/settings")
def settings() -> dict:
    return {
        "providers": {
            "anilist": True, "jikan": True, "tmdb": bool(TMDB_API_KEY),
            "jellyfin": bool(JELLYFIN_API_KEY),
        }
    }


@app.get("/api/works")
def list_works(
    status: str | None = None,
    kind: str | None = None,
    q: str | None = None,
) -> list[dict]:
    sql = """SELECT w.*, s.name AS saga_name FROM works w
             LEFT JOIN sagas s ON s.id=w.saga_id WHERE 1=1"""
    params: list[Any] = []
    if status and status != "all":
        sql += " AND w.status=?"; params.append(status)
    if kind and kind != "all":
        sql += " AND w.kind=?"; params.append(kind)
    if q:
        sql += " AND (w.title LIKE ? OR w.original_title LIKE ? OR s.name LIKE ?)"
        term = f"%{q}%"; params.extend([term, term, term])
    sql += " ORDER BY CASE w.status WHEN 'watching' THEN 0 WHEN 'planned' THEN 1 WHEN 'completed' THEN 2 ELSE 3 END, w.updated_at DESC, w.title COLLATE NOCASE"
    with get_connection() as conn:
        return [_serialize_work(row) for row in conn.execute(sql, params).fetchall()]


@app.post("/api/works", status_code=201)
def create_work(payload: WorkCreate) -> dict:
    data = payload.model_dump()
    now = utc_now()
    with get_connection() as conn:
        if data["saga_id"] is not None:
            saga = conn.execute("SELECT id FROM sagas WHERE id=?", (data["saga_id"],)).fetchone()
            if not saga:
                raise HTTPException(status_code=404, detail="Saga no encontrada")
        if data["saga_id"] is None:
            data["order_index"] = 0
        else:
            max_order = conn.execute(
                "SELECT COALESCE(MAX(order_index),0) AS n FROM works WHERE saga_id=?",
                (data["saga_id"],),
            ).fetchone()["n"]
            requested_order = data["order_index"] if data["order_index"] is not None else int(max_order) + 1
            data["order_index"] = max(1, min(int(requested_order), int(max_order) + 1))
        if data["status"] == "completed":
            data["current_unit"] = data["total_units"]
            data["pause_seconds"] = 0
        max_pause = int(float(data["unit_duration_minutes"] or 0) * 60)
        if max_pause > 0 and int(data["pause_seconds"]) > max_pause:
            raise HTTPException(status_code=422, detail="La pausa no puede superar la duración de la unidad")
        columns = [
            "title", "original_title", "kind", "status", "total_units", "current_unit",
            "unit_duration_minutes", "pause_seconds", "rating", "rating_tag", "synopsis",
            "poster_url", "genres_json", "moods_json", "saga_id", "order_index", "source",
            "external_id", "jellyfin_item_id", "favorite", "created_at", "updated_at",
        ]
        values = [
            data["title"], data["original_title"], data["kind"], data["status"],
            data["total_units"], min(data["current_unit"], data["total_units"]),
            data["unit_duration_minutes"], data["pause_seconds"], data["rating"],
            data["rating_tag"], data["synopsis"], data["poster_url"],
            json.dumps(data["genres"], ensure_ascii=False), json.dumps(data["moods"], ensure_ascii=False),
            data["saga_id"], data["order_index"], data["source"], data["external_id"],
            data["jellyfin_item_id"], int(data["favorite"]), now, now,
        ]
        placeholders = ",".join("?" for _ in columns)
        cursor = conn.execute(f"INSERT INTO works({','.join(columns)}) VALUES({placeholders})", values)
        if data["saga_id"] is not None:
            # Si se inserta una nueva entrega en mitad de la secuencia, el orden se ajusta desde order_index.
            conn.execute(
                "UPDATE works SET order_index=order_index+1 WHERE saga_id=? AND id<>? AND order_index>=?",
                (data["saga_id"], cursor.lastrowid, data["order_index"]),
            )
            conn.execute("UPDATE works SET order_index=? WHERE id=?", (data["order_index"], cursor.lastrowid))
            if data["status"] == "watching":
                ordered = conn.execute(
                    "SELECT id,total_units FROM works WHERE saga_id=? ORDER BY order_index,id",
                    (data["saga_id"],),
                ).fetchall()
                offset = 0
                for entry in ordered:
                    if int(entry["id"]) == int(cursor.lastrowid):
                        break
                    offset += int(entry["total_units"])
                set_absolute_position(conn, int(data["saga_id"]), offset + min(data["current_unit"], data["total_units"]))
                if data["pause_seconds"]:
                    conn.execute("UPDATE works SET pause_seconds=? WHERE id=?", (data["pause_seconds"], cursor.lastrowid))
        return _serialize_work(_get_work(conn, cursor.lastrowid))


@app.get("/api/works/{work_id}")
def get_work(work_id: int) -> dict:
    with get_connection() as conn:
        return _serialize_work(_get_work(conn, work_id))


@app.put("/api/works/{work_id}")
def update_work(work_id: int, payload: WorkUpdate) -> dict:
    data = payload.model_dump(exclude_unset=True)
    with get_connection() as conn:
        current = _get_work(conn, work_id)
        if "saga_id" in data and data["saga_id"] is not None:
            if not conn.execute("SELECT id FROM sagas WHERE id=?", (data["saga_id"],)).fetchone():
                raise HTTPException(status_code=404, detail="Saga no encontrada")
        if "genres" in data:
            data["genres_json"] = json.dumps(data.pop("genres"), ensure_ascii=False)
        if "moods" in data:
            data["moods_json"] = json.dumps(data.pop("moods"), ensure_ascii=False)
        if "favorite" in data:
            data["favorite"] = int(data["favorite"])

        old_saga = current["saga_id"]
        target_saga = data.get("saga_id", old_saga)
        requested_status = data.get("status", current["status"])
        requested_total = int(data.get("total_units", current["total_units"]))
        requested_unit = min(int(data.get("current_unit", current["current_unit"])), requested_total)
        progress_changed = (
            ("current_unit" in data and requested_unit != int(current["current_unit"]))
            or ("status" in data and requested_status != current["status"])
        )
        map_saga_progress = (
            target_saga is not None
            and requested_status in {"watching", "completed"}
            and (progress_changed or (target_saga != old_saga and requested_status == "watching"))
        )

        if target_saga is None:
            if old_saga is not None:
                conn.execute(
                    "UPDATE works SET order_index=order_index-1 WHERE saga_id=? AND order_index>? AND id<>?",
                    (old_saga, int(current["order_index"]), work_id),
                )
            data["order_index"] = 0
        else:
            changing_saga = target_saga != old_saga
            needs_reorder = changing_saga or "order_index" in data
            if needs_reorder:
                max_order = conn.execute(
                    "SELECT COALESCE(MAX(order_index),0) AS n FROM works WHERE saga_id=? AND id<>?",
                    (target_saga, work_id),
                ).fetchone()["n"]
                requested_order = data.get("order_index")
                if changing_saga:
                    maximum_target = int(max_order) + 1
                else:
                    sibling_count = conn.execute(
                        "SELECT COUNT(*) AS n FROM works WHERE saga_id=? AND id<>?",
                        (target_saga, work_id),
                    ).fetchone()["n"]
                    maximum_target = int(sibling_count) + 1
                target_order = int(requested_order) if requested_order is not None else maximum_target
                target_order = max(1, min(target_order, maximum_target))
                if changing_saga:
                    if old_saga is not None:
                        conn.execute(
                            "UPDATE works SET order_index=order_index-1 WHERE saga_id=? AND order_index>? AND id<>?",
                            (old_saga, int(current["order_index"]), work_id),
                        )
                    conn.execute(
                        "UPDATE works SET order_index=order_index+1 WHERE saga_id=? AND order_index>=?",
                        (target_saga, target_order),
                    )
                else:
                    old_order = int(current["order_index"])
                    if target_order < old_order:
                        conn.execute(
                            "UPDATE works SET order_index=order_index+1 WHERE saga_id=? AND id<>? AND order_index>=? AND order_index<?",
                            (target_saga, work_id, target_order, old_order),
                        )
                    elif target_order > old_order:
                        conn.execute(
                            "UPDATE works SET order_index=order_index-1 WHERE saga_id=? AND id<>? AND order_index>? AND order_index<=?",
                            (target_saga, work_id, old_order, target_order),
                        )
                data["order_index"] = target_order

        if requested_status == "completed" and not map_saga_progress:
            data["current_unit"] = requested_total
            data["pause_seconds"] = 0
        elif "total_units" in data and "current_unit" not in data:
            data["current_unit"] = min(int(current["current_unit"]), requested_total)
        if "current_unit" in data and not map_saga_progress:
            data["current_unit"] = requested_unit
            if data.get("status") is None and current["status"] == "completed" and requested_unit < requested_total:
                data["status"] = "watching"

        requested_duration = float(data.get("unit_duration_minutes", current["unit_duration_minutes"]) or 0)
        if "unit_duration_minutes" in data and "pause_seconds" not in data and requested_duration > 0:
            # Al acortar la duración, conserva una pausa válida en vez de dejar
            # el progreso temporal fuera del rango de la unidad.
            data["pause_seconds"] = min(int(current["pause_seconds"]), int(requested_duration * 60))
        if "pause_seconds" in data and requested_duration > 0 and int(data["pause_seconds"]) > int(requested_duration * 60):
            raise HTTPException(status_code=422, detail="La pausa no puede superar la duración de la unidad")

        # La edición del episodio dentro de una saga se traduce a posición absoluta.
        # Así nunca quedan dos entregas marcadas simultáneamente como "Viendo".
        if map_saga_progress:
            data.pop("current_unit", None)
            data.pop("status", None)
            if requested_status == "completed":
                data.pop("pause_seconds", None)
            elif "pause_seconds" in data:
                duration = float(data.get("unit_duration_minutes", current["unit_duration_minutes"]) or 0)
                if duration > 0 and int(data["pause_seconds"]) > int(duration * 60):
                    raise HTTPException(status_code=422, detail="La pausa no puede superar la duración de la unidad")

        now = utc_now()
        if data:
            data["updated_at"] = now
            sets = ",".join(f"{key}=?" for key in data)
            conn.execute(f"UPDATE works SET {sets} WHERE id=?", [*data.values(), work_id])

        if map_saga_progress:
            ordered = conn.execute(
                "SELECT id,total_units FROM works WHERE saga_id=? ORDER BY order_index,id", (target_saga,)
            ).fetchall()
            offset = 0
            for entry in ordered:
                if int(entry["id"]) == work_id:
                    break
                offset += int(entry["total_units"])
            absolute = offset + requested_total + 1 if requested_status == "completed" else offset + requested_unit
            try:
                set_absolute_position(conn, int(target_saga), absolute)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            if requested_status == "watching" and payload.pause_seconds is not None:
                conn.execute("UPDATE works SET pause_seconds=?, updated_at=? WHERE id=?", (payload.pause_seconds, utc_now(), work_id))

        return _serialize_work(_get_work(conn, work_id))

@app.delete("/api/works/{work_id}", status_code=204)
def delete_work(work_id: int) -> None:
    with get_connection() as conn:
        if not conn.execute("SELECT id FROM works WHERE id=?", (work_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Obra no encontrada")
        conn.execute("DELETE FROM works WHERE id=?", (work_id,))


@app.post("/api/works/{work_id}/advance")
def advance_work(work_id: int) -> dict:
    with get_connection() as conn:
        row = _get_work(conn, work_id)
        if row["saga_id"] is not None:
            snapshot = advance_saga(conn, int(row["saga_id"]))
            serialized = _saga_json(conn, int(row["saga_id"]))
            serialized["notice"] = "Avanzaste una unidad en la secuencia de la saga."
            return serialized
        total = int(row["total_units"])
        current = int(row["current_unit"])
        now = utc_now()
        if row["status"] == "completed":
            return _serialize_work(row)
        if current < total:
            conn.execute(
                "UPDATE works SET current_unit=?, status='watching', pause_seconds=0, updated_at=? WHERE id=?",
                (current + 1, now, work_id),
            )
        else:
            conn.execute(
                "UPDATE works SET status='completed', current_unit=total_units, pause_seconds=0, updated_at=? WHERE id=?",
                (now, work_id),
            )
        return _serialize_work(_get_work(conn, work_id))


@app.put("/api/works/{work_id}/pause")
def update_pause(work_id: int, payload: PauseUpdate) -> dict:
    try:
        seconds = payload.pause_seconds if payload.pause_seconds is not None else _parse_pause_time(payload.pause_time or "")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    with get_connection() as conn:
        row = _get_work(conn, work_id)
        max_seconds = int(float(row["unit_duration_minutes"]) * 60)
        if max_seconds > 0 and seconds > max_seconds:
            raise HTTPException(status_code=422, detail=f"La pausa no puede superar la duración de la unidad ({max_seconds // 60} min)")
        conn.execute("UPDATE works SET pause_seconds=?, updated_at=? WHERE id=?", (seconds, utc_now(), work_id))
        return _serialize_work(_get_work(conn, work_id))


@app.get("/api/sagas")
def list_sagas() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute("SELECT id FROM sagas ORDER BY name COLLATE NOCASE").fetchall()
        return [_saga_json(conn, row["id"]) for row in rows]


@app.post("/api/sagas", status_code=201)
def create_saga(payload: SagaCreate) -> dict:
    now = utc_now()
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO sagas(name,normalized_title,description,created_at,updated_at) VALUES(?,?,?,?,?)",
            (payload.name.strip(), normalize_title(payload.name), payload.description, now, now),
        )
        return _saga_json(conn, cursor.lastrowid)


@app.put("/api/sagas/{saga_id}/absolute-position")
def set_saga_position(saga_id: int, payload: AbsolutePosition) -> dict:
    with get_connection() as conn:
        try:
            set_absolute_position(conn, saga_id, payload.absolute_unit)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return _saga_json(conn, saga_id)


@app.post("/api/sagas/{saga_id}/advance")
def advance_saga_position(saga_id: int) -> dict:
    with get_connection() as conn:
        try:
            advance_saga(conn, saga_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return _saga_json(conn, saga_id)


@app.put("/api/sagas/{saga_id}/order")
def update_saga_order(saga_id: int, payload: ReorderRequest) -> dict:
    with get_connection() as conn:
        if not conn.execute("SELECT id FROM sagas WHERE id=?", (saga_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Saga no encontrada")
        try:
            reorder_saga(conn, saga_id, payload.ordered_work_ids)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return _saga_json(conn, saga_id)


@app.delete("/api/sagas/{saga_id}", status_code=204)
def delete_saga(saga_id: int) -> None:
    with get_connection() as conn:
        if not conn.execute("SELECT id FROM sagas WHERE id=?", (saga_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Saga no encontrada")
        conn.execute("DELETE FROM sagas WHERE id=?", (saga_id,))


@app.get("/api/metadata/search")
async def metadata_search(
    provider: str = Query(default="anilist"), q: str = Query(min_length=1), limit: int = Query(default=8, ge=1, le=15)
) -> dict:
    try:
        results = await search_metadata(provider, q, limit)
        return {"provider": provider, "results": results}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail=f"{provider} respondió {exc.response.status_code}. Intenta de nuevo más tarde.") from exc
    except (httpx.HTTPError, RuntimeError) as exc:
        raise HTTPException(status_code=502, detail=f"No se pudo consultar {provider}: {exc}") from exc


@app.get("/api/metadata/suggest-saga")
def metadata_suggest_saga(title: str = Query(min_length=1)) -> list[dict]:
    with get_connection() as conn:
        return suggest_sagas(conn, title)


@app.get("/api/recommendations")
def recommendations(limit: int = Query(default=8, ge=1, le=30)) -> list[dict]:
    with get_connection() as conn:
        return recommend(conn, limit)


@app.get("/api/roulette")
def roulette(
    mood: str | None = None,
    status: str = "planned",
    max_minutes: int = Query(default=0, ge=0, le=1440),
) -> dict:
    import random
    with get_connection() as conn:
        rows = conn.execute(
            """SELECT w.*, s.name AS saga_name FROM works w
               LEFT JOIN sagas s ON s.id=w.saga_id WHERE w.status IN ('planned','watching')"""
        ).fetchall()
        candidates = []
        for row in rows:
            moods = json.loads(row["moods_json"] or "[]")
            if mood and mood != "all" and mood not in moods:
                continue
            if status != "all" and row["status"] != status:
                continue
            minutes = float(row["unit_duration_minutes"] or 0)
            if row["status"] == "watching":
                minutes = max(0.0, minutes - float(row["pause_seconds"] or 0) / 60)
            if max_minutes > 0 and minutes > max_minutes:
                continue
            candidates.append(_serialize_work(row))
        if not candidates:
            return {"result": None, "count": 0, "message": "No hay obras que coincidan con esos filtros."}
        selected = random.choice(candidates)
        remaining = float(selected["unit_duration_minutes"] or 0)
        if selected["status"] == "watching":
            remaining = max(0.0, remaining - float(selected["pause_seconds"] or 0) / 60)
        selected["suggested_session_minutes"] = round(remaining)
        return {"result": selected, "count": len(candidates), "message": f"Sorteo entre {len(candidates)} opciones."}


@app.get("/api/stats")
def stats() -> dict:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM works").fetchall()
    status_counts = {key: 0 for key in ("watching", "completed", "dropped", "planned")}
    movies = 0
    series = 0
    ratings = []
    total_watched_minutes = 0.0
    for row in rows:
        status_counts[row["status"]] = status_counts.get(row["status"], 0) + 1
        if row["kind"] == "movie":
            movies += 1
        else:
            series += 1
        if row["rating"] is not None:
            ratings.append(float(row["rating"]))
        units = int(row["total_units"])
        current = min(int(row["current_unit"]), units)
        duration = float(row["unit_duration_minutes"])
        if row["status"] == "completed":
            total_watched_minutes += units * duration
        elif row["status"] in {"watching", "dropped"}:
            total_watched_minutes += max(0, current - 1) * duration
            total_watched_minutes += min(float(row["pause_seconds"]) / 60, duration)
    total = len(rows)
    return {
        "total_works": total,
        "status_counts": status_counts,
        "movies": movies,
        "series_and_other": series,
        "movie_share": round(movies / total * 100, 1) if total else 0,
        "series_share": round(series / total * 100, 1) if total else 0,
        "average_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
        "rated_count": len(ratings),
        "hours_watched": round(total_watched_minutes / 60, 1),
    }
