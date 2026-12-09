"""Operaciones para mantener una línea secuencial unificada por saga."""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
import sqlite3
from .database import utc_now


def normalize_title(value: str) -> str:
    text = unicodedata.normalize("NFKD", value or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).lower()
    text = re.sub(r"\b(temporada|season|part|parte|cour|ova|special|especial|movie|pelicula|film)\b", " ", text)
    text = re.sub(r"\b(s\d{1,2}|\d{4})\b", " ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return " ".join(text.split())


def suggest_sagas(conn: sqlite3.Connection, title: str, limit: int = 4) -> list[dict]:
    normalized = normalize_title(title)
    if not normalized:
        return []
    rows = conn.execute("SELECT id, name, normalized_title FROM sagas ORDER BY name COLLATE NOCASE").fetchall()
    suggestions = []
    for row in rows:
        candidate = row["normalized_title"] or normalize_title(row["name"])
        ratio = SequenceMatcher(None, normalized, candidate).ratio()
        left, right = set(normalized.split()), set(candidate.split())
        overlap = len(left & right) / max(1, len(left | right))
        score = max(ratio, overlap)
        if normalized in candidate or candidate in normalized:
            score = max(score, 0.88)
        if score >= 0.48:
            suggestions.append({"id": row["id"], "name": row["name"], "match": round(score, 2)})
    return sorted(suggestions, key=lambda item: item["match"], reverse=True)[:limit]


def get_saga_entries(conn: sqlite3.Connection, saga_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM works WHERE saga_id=? ORDER BY order_index ASC, id ASC", (saga_id,)
    ).fetchall()


def saga_snapshot(conn: sqlite3.Connection, saga_id: int) -> dict:
    saga = conn.execute("SELECT * FROM sagas WHERE id=?", (saga_id,)).fetchone()
    if not saga:
        raise ValueError("Saga no encontrada")
    entries = get_saga_entries(conn, saga_id)
    total = sum(int(row["total_units"]) for row in entries)
    current_absolute = 0
    current_entry = None
    offset = 0
    for row in entries:
        if row["status"] == "watching":
            current_absolute = offset + min(int(row["current_unit"]), int(row["total_units"]))
            current_entry = row
            break
        offset += int(row["total_units"])
    if current_entry is None:
        offset = 0
        for row in entries:
            if row["status"] == "planned":
                current_absolute = offset + 1
                current_entry = row
                break
            offset += int(row["total_units"])
    if current_entry is None and entries and all(row["status"] == "completed" for row in entries):
        current_absolute = total + 1
    current_fraction = 0.0
    if current_entry is not None:
        duration = float(current_entry["unit_duration_minutes"] or 0)
        if duration > 0:
            current_fraction = min(1.0, float(current_entry["pause_seconds"] or 0) / (duration * 60))
    watched_units = total if entries and all(row["status"] == "completed" for row in entries) else max(0, current_absolute - 1) + current_fraction
    return {
        "id": saga["id"], "name": saga["name"], "description": saga["description"],
        "total_units": total, "current_absolute": current_absolute,
        "progress_percent": round(min(100, watched_units / total * 100), 1) if total else 0,
        "is_complete": bool(entries) and all(row["status"] == "completed" for row in entries),
        "entries": entries,
    }


def set_absolute_position(conn: sqlite3.Connection, saga_id: int, absolute_unit: int) -> dict:
    """Establece la unidad 1-based que se está viendo; total+1 termina la saga."""
    snapshot = saga_snapshot(conn, saga_id)
    entries = snapshot["entries"]
    total = snapshot["total_units"]
    if not entries:
        raise ValueError("Agrega al menos una entrega a la saga")
    if absolute_unit < 1 or absolute_unit > total + 1:
        raise ValueError(f"La posición debe estar entre 1 y {total + 1}")

    now = utc_now()
    if absolute_unit == total + 1:
        for row in entries:
            conn.execute(
                "UPDATE works SET status='completed', current_unit=total_units, pause_seconds=0, updated_at=? WHERE id=?",
                (now, row["id"]),
            )
    else:
        remaining = absolute_unit
        target_id = None
        target_local = 1
        for row in entries:
            units = int(row["total_units"])
            if remaining > units:
                conn.execute(
                    "UPDATE works SET status='completed', current_unit=total_units, pause_seconds=0, updated_at=? WHERE id=?",
                    (now, row["id"]),
                )
                remaining -= units
            else:
                target_id = int(row["id"])
                target_local = remaining
                conn.execute(
                    "UPDATE works SET status='watching', current_unit=?, pause_seconds=0, updated_at=? WHERE id=?",
                    (target_local, now, target_id),
                )
                remaining = 0
                break
        if target_id is not None:
            after = False
            for row in entries:
                if int(row["id"]) == target_id:
                    after = True
                    continue
                if after:
                    conn.execute(
                        "UPDATE works SET status='planned', current_unit=1, pause_seconds=0, updated_at=? WHERE id=?",
                        (now, row["id"]),
                    )
    return saga_snapshot(conn, saga_id)


def advance_saga(conn: sqlite3.Connection, saga_id: int) -> dict:
    snapshot = saga_snapshot(conn, saga_id)
    if snapshot["is_complete"]:
        return snapshot
    has_active_entry = any(row["status"] == "watching" for row in snapshot["entries"])
    current = snapshot["current_absolute"] or 1
    # Si todavía no hay ninguna entrega activa, +1 inicia la primera pendiente
    # en vez de saltarla como si ya estuviera en reproducción.
    target = current + 1 if has_active_entry else current
    return set_absolute_position(conn, saga_id, min(snapshot["total_units"] + 1, target))


def reorder_saga(conn: sqlite3.Connection, saga_id: int, ordered_work_ids: list[int]) -> None:
    entries = get_saga_entries(conn, saga_id)
    existing = {int(row["id"]) for row in entries}
    if set(ordered_work_ids) != existing or len(ordered_work_ids) != len(existing):
        raise ValueError("Debes enviar una vez cada entrega que pertenece a la saga")
    now = utc_now()
    for order, work_id in enumerate(ordered_work_ids, start=1):
        conn.execute(
            "UPDATE works SET order_index=?, updated_at=? WHERE id=? AND saga_id=?",
            (order, now, work_id, saga_id),
        )
