"""Recomendaciones calmadas basadas únicamente en la biblioteca local."""
from __future__ import annotations

import json
import sqlite3
from collections import Counter


def _decode(value: str | None) -> list[str]:
    try:
        parsed = json.loads(value or "[]")
        return parsed if isinstance(parsed, list) else []
    except (json.JSONDecodeError, TypeError):
        return []


def recommend(conn: sqlite3.Connection, limit: int = 8) -> list[dict]:
    rows = conn.execute(
        """SELECT w.*, s.name AS saga_name FROM works w
           LEFT JOIN sagas s ON s.id=w.saga_id
           WHERE w.status='planned'
           ORDER BY w.updated_at DESC"""
    ).fetchall()
    all_rows = conn.execute("SELECT * FROM works WHERE rating IS NOT NULL AND rating >= 8.0").fetchall()
    favorite_genres = Counter(genre for row in all_rows for genre in _decode(row["genres_json"]))
    favorite_moods = Counter(mood for row in all_rows for mood in _decode(row["moods_json"]))
    high_rated_titles = {row["saga_id"] for row in all_rows if row["saga_id"] is not None}

    next_saga_work_ids: set[int] = set()
    active_saga_ids = {
        row["saga_id"] for row in conn.execute(
            "SELECT DISTINCT saga_id FROM works WHERE saga_id IS NOT NULL AND status='watching'"
        ).fetchall()
    }
    for saga_id in active_saga_ids:
        ordered = conn.execute(
            "SELECT id,status FROM works WHERE saga_id=? ORDER BY order_index,id", (saga_id,)
        ).fetchall()
        current_index = next((i for i, row in enumerate(ordered) if row["status"] == "watching"), None)
        if current_index is not None and current_index + 1 < len(ordered):
            next_row = ordered[current_index + 1]
            if next_row["status"] in {"planned", "watching"}:
                next_saga_work_ids.add(int(next_row["id"]))

    recommendations = []
    for row in rows:
        genres = _decode(row["genres_json"])
        score = 1.0
        reasons = []
        shared = [genre for genre in genres if genre in favorite_genres]
        if shared:
            score += sum(min(1.5, favorite_genres[g] * 0.35) for g in shared)
            reasons.append("Coincide con tus géneros mejor valorados")
        moods = _decode(row["moods_json"])
        shared_moods = [mood for mood in moods if mood in favorite_moods]
        if shared_moods:
            score += sum(min(1.0, favorite_moods[mood] * 0.3) for mood in shared_moods)
            reasons.append("Comparte moods de obras que calificaste alto")
        if row["saga_id"] in high_rated_titles:
            score += 1.2
            reasons.append("Pertenece a una saga que has puntuado alto")
        if int(row["id"]) in next_saga_work_ids:
            score += 3.0
            reasons.insert(0, "Siguiente entrega natural de una saga activa")
        if not reasons:
            reasons.append("Está pendiente en tu biblioteca")
        duration = float(row["unit_duration_minutes"] or 0)
        if row["kind"] == "movie":
            duration = duration * max(1, int(row["total_units"]))
        recommendations.append({
            "id": row["id"], "title": row["title"], "kind": row["kind"],
            "status": row["status"], "poster_url": row["poster_url"],
            "rating": row["rating"], "saga_name": row["saga_name"],
            "genres": genres, "moods": moods,
            "estimated_minutes": round(duration), "score": round(score, 2),
            "reasons": reasons,
        })
    recommendations.sort(key=lambda item: (item["score"], item["status"] == "watching"), reverse=True)
    return recommendations[:max(1, min(limit, 30))]
