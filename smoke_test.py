"""Prueba rápida de API y del contador de saga. Ejecutar desde la raíz del proyecto."""
from __future__ import annotations

import os
import tempfile
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from fastapi.testclient import TestClient


def main() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        os.environ["DATABASE_PATH"] = str(Path(temp_dir) / "smoke.sqlite3")
        # Importar después de fijar DATABASE_PATH, porque la ruta se lee al importar config.
        from app.main import app

        with TestClient(app) as client:
            assert client.get("/api/health").status_code == 200
            works = client.get("/api/works").json()
            assert len(works) == 5, "Debe insertar las cinco entregas de ejemplo"
            sagas = client.get("/api/sagas").json()
            assert len(sagas) == 1 and sagas[0]["total_units"] == 25
            saga_id = sagas[0]["id"]
            position = client.put(f"/api/sagas/{saga_id}/absolute-position", json={"absolute_unit": 16})
            assert position.status_code == 200
            state = position.json()
            assert state["current_absolute"] == 16
            assert [entry["status"] for entry in state["entries"]] == [
                "completed", "completed", "completed", "watching", "planned"
            ]
            assert state["entries"][3]["current_unit"] == 2
            advanced = client.post(f"/api/sagas/{saga_id}/advance")
            assert advanced.status_code == 200 and advanced.json()["current_absolute"] == 17
            assert client.get("/api/stats").status_code == 200
            assert client.get("/api/recommendations").status_code == 200
            print("OK: biblioteca demo, contador absoluto, +1, estadísticas y recomendaciones.")


if __name__ == "__main__":
    main()
