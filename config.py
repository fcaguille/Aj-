"""Configuración mínima cargada desde variables de entorno y .env."""
from __future__ import annotations

import os
from pathlib import Path


def load_env_file(path: Path | None = None) -> None:
    """Carga un .env simple sin depender de python-dotenv."""
    env_path = path or Path.cwd() / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


load_env_file()

APP_HOST = os.getenv("APP_HOST", "127.0.0.1").strip()
APP_PORT = int(os.getenv("APP_PORT", "8000"))
DATABASE_PATH = os.getenv("DATABASE_PATH", "./data/media_library.sqlite3")
JELLYFIN_URL = os.getenv("JELLYFIN_URL", "http://localhost:8096").rstrip("/")
JELLYFIN_API_KEY = os.getenv("JELLYFIN_API_KEY", "").strip()
JELLYFIN_USER_ID = os.getenv("JELLYFIN_USER_ID", "").strip()
TMDB_API_KEY = os.getenv("TMDB_API_KEY", "").strip()


def jellyfin_auth_headers() -> dict[str, str]:
    """Cabeceras modernas de Jellyfin; compatibles con versiones recientes.

    La API key nunca se añade a la URL para evitar filtrarla en logs o historial.
    """
    if not JELLYFIN_API_KEY:
        return {"Accept": "application/json"}
    token = JELLYFIN_API_KEY.replace('\\', '\\\\').replace('"', '\\"')
    authorization = (
        'MediaBrowser Client="Media Super App", Device="macOS", '
        'DeviceId="media-super-app", Version="1.0.0", '
        f'Token="{token}"'
    )
    return {"Authorization": authorization, "Accept": "application/json"}
