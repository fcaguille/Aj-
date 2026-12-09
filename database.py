"""Acceso SQLite, esquema y biblioteca de demostración."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from .config import DATABASE_PATH


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _database_file() -> Path:
    path = Path(DATABASE_PATH).expanduser()
    if not path.is_absolute():
        path = (Path.cwd() / path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(_database_file(), timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA busy_timeout = 15000")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database() -> None:
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS app_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sagas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                normalized_title TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS works (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                original_title TEXT NOT NULL DEFAULT '',
                kind TEXT NOT NULL DEFAULT 'series'
                    CHECK(kind IN ('series','season','movie','ova','special')),
                status TEXT NOT NULL DEFAULT 'planned'
                    CHECK(status IN ('watching','completed','dropped','planned')),
                total_units INTEGER NOT NULL DEFAULT 1 CHECK(total_units >= 1),
                current_unit INTEGER NOT NULL DEFAULT 1 CHECK(current_unit >= 1),
                unit_duration_minutes REAL NOT NULL DEFAULT 24 CHECK(unit_duration_minutes >= 0),
                pause_seconds INTEGER NOT NULL DEFAULT 0 CHECK(pause_seconds >= 0),
                rating REAL CHECK(rating IS NULL OR (rating >= 1 AND rating <= 10)),
                rating_tag TEXT NOT NULL DEFAULT '',
                synopsis TEXT NOT NULL DEFAULT '',
                poster_url TEXT NOT NULL DEFAULT '',
                genres_json TEXT NOT NULL DEFAULT '[]',
                moods_json TEXT NOT NULL DEFAULT '[]',
                saga_id INTEGER REFERENCES sagas(id) ON DELETE SET NULL,
                order_index INTEGER NOT NULL DEFAULT 0,
                source TEXT NOT NULL DEFAULT 'manual',
                external_id TEXT NOT NULL DEFAULT '',
                jellyfin_item_id TEXT NOT NULL DEFAULT '',
                favorite INTEGER NOT NULL DEFAULT 0 CHECK(favorite IN (0,1)),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_works_status ON works(status);
            CREATE INDEX IF NOT EXISTS idx_works_saga_order ON works(saga_id, order_index, id);
            CREATE INDEX IF NOT EXISTS idx_works_title ON works(title COLLATE NOCASE);
            """
        )
        seeded = conn.execute("SELECT value FROM app_meta WHERE key='demo_seeded'").fetchone()
        if seeded is None:
            count = conn.execute("SELECT COUNT(*) AS n FROM works").fetchone()["n"]
            if count == 0:
                _seed_demo(conn)
            conn.execute("INSERT INTO app_meta(key,value) VALUES('demo_seeded','1')")


def _seed_demo(conn: sqlite3.Connection) -> None:
    now = utc_now()
    cursor = conn.execute(
        "INSERT INTO sagas(name, normalized_title, description, created_at, updated_at) VALUES(?,?,?,?,?)",
        (
            "Crónicas de Aetheria",
            "cronicas de aetheria",
            "Saga de demostración para probar el contador absoluto entre temporadas, OVAs, películas y especiales.",
            now,
            now,
        ),
    )
    saga_id = cursor.lastrowid
    demo_works = [
        {
            "title": "Crónicas de Aetheria — Temporada 1",
            "kind": "season", "status": "watching", "total_units": 12,
            "current_unit": 4, "duration": 24, "genres": ["Aventura", "Fantasía"],
            "moods": ["Ligero / Confort", "Aventura"], "order": 1,
            "synopsis": "Doce episodios presentan el mundo de Aetheria y el comienzo del viaje.",
        },
        {
            "title": "Crónicas de Aetheria — OVA: El eco del portal",
            "kind": "ova", "status": "planned", "total_units": 1,
            "current_unit": 1, "duration": 32, "genres": ["Fantasía", "Misterio"],
            "moods": ["Misterio / Cerebral"], "order": 2,
            "synopsis": "Una historia complementaria que conecta las dos temporadas.",
        },
        {
            "title": "Crónicas de Aetheria — La última órbita",
            "kind": "movie", "status": "planned", "total_units": 1,
            "current_unit": 1, "duration": 105, "genres": ["Aventura", "Ciencia ficción"],
            "moods": ["Emotivo", "Adrenalina / Acción"], "order": 3,
            "synopsis": "Película que amplía el conflicto principal de la saga.",
        },
        {
            "title": "Crónicas de Aetheria — Temporada 2",
            "kind": "season", "status": "planned", "total_units": 10,
            "current_unit": 1, "duration": 25, "genres": ["Aventura", "Fantasía"],
            "moods": ["Adrenalina / Acción", "Aventura"], "order": 4,
            "synopsis": "Diez episodios para cerrar el arco principal.",
        },
        {
            "title": "Crónicas de Aetheria — Especial: Después del viaje",
            "kind": "special", "status": "planned", "total_units": 1,
            "current_unit": 1, "duration": 18, "genres": ["Fantasía", "Slice of Life"],
            "moods": ["Ligero / Confort"], "order": 5,
            "synopsis": "Epílogo breve situado después del desenlace.",
        },
    ]
    for item in demo_works:
        conn.execute(
            """INSERT INTO works(
                title, original_title, kind, status, total_units, current_unit,
                unit_duration_minutes, pause_seconds, synopsis, genres_json, moods_json,
                saga_id, order_index, source, created_at, updated_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                item["title"], "", item["kind"], item["status"], item["total_units"],
                item["current_unit"], item["duration"], 0, item["synopsis"],
                json.dumps(item["genres"], ensure_ascii=False),
                json.dumps(item["moods"], ensure_ascii=False), saga_id,
                item["order"], "demo", now, now,
            ),
        )


def row_to_work(row: sqlite3.Row) -> dict:
    item = dict(row)
    item["genres"] = json.loads(item.pop("genres_json", "[]") or "[]")
    item["moods"] = json.loads(item.pop("moods_json", "[]") or "[]")
    item["favorite"] = bool(item.get("favorite", 0))
    item["total_duration_minutes"] = round(
        float(item.get("total_units", 1)) * float(item.get("unit_duration_minutes", 0)), 1
    )
    total_units = max(1, int(item.get("total_units", 1)))
    current_unit = min(total_units, max(1, int(item.get("current_unit", 1))))
    duration = max(0.0, float(item.get("unit_duration_minutes", 0)))
    pause_minutes = min(float(item.get("pause_seconds", 0)) / 60, duration) if duration else 0.0
    watched_units = total_units if item.get("status") == "completed" else (current_unit - 1) + (pause_minutes / duration if duration else 0.0)
    item["progress_percent"] = round(min(100, max(0, watched_units / total_units * 100)), 1)
    item["pause_hms"] = seconds_to_hms(int(item.get("pause_seconds", 0)))
    return item


def seconds_to_hms(seconds: int) -> str:
    seconds = max(0, int(seconds))
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"
