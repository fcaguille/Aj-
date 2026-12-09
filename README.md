# Media Shelf — Súper App personal de series, películas y sagas

Aplicación local de una sola persona para mantener una biblioteca audiovisual con FastAPI, SQLite y frontend HTML/CSS/JavaScript vanilla. No utiliza Node.js, npm, yarn, pnpm, bun, Deno, React, Vue ni bundlers.

## Requisitos

- macOS con Python 3.10 o superior (recomendado Python 3.11/3.12).
- `pip` incluido con Python.
- Opcional: Jellyfin accesible desde el Mac y/o una clave TMDB.

## Instalación en macOS

Abre Terminal y entra a la carpeta del proyecto:

```bash
cd media_super_app
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

Edita `.env` si necesitas configurar Jellyfin o TMDB. La aplicación no requiere claves para AniList ni Jikan.

Inicia en localhost:

```bash
python run.py
```

Abre `http://127.0.0.1:8000`.

### Acceso desde tu red Tailscale

1. Instala/inicia Tailscale en el Mac donde corre la aplicación.
2. Obtén la IP Tailscale del Mac:

   ```bash
   tailscale ip -4
   ```

3. Inicia explícitamente en esa IP:

   ```bash
   python run.py --host 100.x.y.z --port 8000
   ```

   También puedes configurar `APP_HOST=100.x.y.z` en `.env` y ejecutar `python run.py`.
4. Desde otro dispositivo de tu tailnet abre `http://100.x.y.z:8000`.

`run.py` restringe el bind a localhost o al rango CGNAT de Tailscale `100.64.0.0/10`; no permite publicar por accidente en `0.0.0.0` o una IP pública. Esto no sustituye las ACL de Tailscale ni una autenticación: conserva tu tailnet privada, usa ACL restrictivas y no reenvíes el puerto desde el router.

## Configuración opcional

### Jellyfin — solo lectura

En `.env`:

```dotenv
JELLYFIN_URL=http://localhost:8096
JELLYFIN_API_KEY=tu_api_key_de_solo_lectura
JELLYFIN_USER_ID=tu_user_id_opcional
```

Genera una API key desde el panel de administración de Jellyfin. La aplicación usa la cabecera moderna `Authorization: MediaBrowser ...` (en lugar de enviar la clave en la URL o en `X-Emby-Token`) y consulta elementos y metadatos en modo de solo lectura: no crea, modifica ni elimina contenido en Jellyfin. Para obtener el tiempo de reanudación por usuario, configura también `JELLYFIN_USER_ID`; la consulta solicita expresamente los datos de usuario de los episodios. La búsqueda puede devolver una entrada de tipo especial cuando importas un episodio individual; una serie se importa como una sola entrega con el total de episodios calculado.

Las carátulas de Jellyfin se sirven mediante un proxy de FastAPI (`/api/jellyfin/images/...`), por lo que la API key no se expone al navegador. Si Jellyfin está en otro equipo, cambia `JELLYFIN_URL` por un host/IP alcanzable desde el Mac que ejecuta Media Shelf. Reinicia el servidor después de editar `.env`. En series y temporadas, cuando Jellyfin devuelve datos de usuario, se intenta detectar la primera unidad no terminada con `PlaybackPositionTicks` y se precargan la unidad actual y su posición de pausa.

### TMDB

```dotenv
TMDB_API_KEY=tu_clave_v3
```

AniList y Jikan permanecen disponibles sin clave. Las claves nunca se envían al JavaScript del navegador.

## Contador absoluto de saga

El campo `Unidad absoluta` representa la **unidad actual que toca ver**, numerada desde 1 y recorrida en el orden configurado de las entregas. Una serie con 12 episodios ocupa 12 posiciones; una película, OVA o especial de una unidad ocupa 1.

Ejemplo de la saga de demostración:

| Entrega | Unidades | Rango absoluto |
|---|---:|---:|
| Temporada 1 | 12 | 1–12 |
| OVA | 1 | 13 |
| Película | 1 | 14 |
| Temporada 2 | 10 | 15–24 |
| Especial | 1 | 25 |

Al establecer `16`, la temporada 1, OVA, película y la unidad 1 de la temporada 2 quedan antes de la posición indicada; la temporada 2 queda en estado **Viendo**, unidad local 2. Las entregas anteriores se marcan **Terminado** y las posteriores **Planeo ver**. `+1` avanza una unidad. La posición `total + 1` termina toda la saga. En este ejemplo, la saga contiene 25 unidades y el valor `26` marca todo como terminado.

## Tiempo de pausa y estimaciones

El tiempo de pausa se almacena como segundos dentro de la unidad actual. Admite `HH:MM:SS`, `MM:SS` o minutos decimales. El porcentaje de progreso por obra/saga cuenta las unidades anteriores como completadas y añade la fracción recorrida de la unidad actual; el tiempo visto suma las unidades completadas más la posición de pausa actual. Al editar la unidad de una entrega que pertenece a una saga, el backend traduce ese cambio a la posición absoluta de la saga para conservar una sola entrega activa. Son estimaciones basadas en las duraciones registradas, no telemetría de reproducción.

## Datos de demostración

En el primer arranque, si la tabla de obras está vacía, se inserta la saga **Crónicas de Aetheria** con una temporada, una OVA, una película, una segunda temporada y un especial. La posición inicial está en la unidad 4 de la primera temporada. El ejemplo se crea una sola vez. La aplicación registra ese primer intento en la tabla interna `app_meta`, por lo que borrar después todas las obras no volverá a insertar automáticamente la demo.

Base de datos: `data/media_library.sqlite3` (se crea automáticamente). Para reiniciar la demo, detén el servidor y elimina este archivo SQLite junto con sus archivos `-wal` y `-shm`; el siguiente arranque lo recreará.

## Estructura

```text
media_super_app/
├── requirements.txt
├── .env.example
├── README.md
├── run.py
├── scripts/
│   └── smoke_test.py
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── database.py
│   ├── metadata_fetcher.py
│   ├── saga_resolver.py
│   ├── recommender.py
│   └── main.py
└── static/
    ├── index.html
    ├── css/styles.css
    └── js/
        ├── api.js
        ├── app.js
        ├── modal.js
        ├── utils.js
        └── views.js
```

## Endpoints principales

- `GET /api/works`, `POST /api/works`, `GET /api/works/{id}`, `PUT /api/works/{id}`, `DELETE /api/works/{id}`
- `POST /api/works/{id}/advance`, `PUT /api/works/{id}/pause`
- `GET /api/sagas`, `POST /api/sagas`, `PUT /api/sagas/{id}/absolute-position`, `POST /api/sagas/{id}/advance`, `PUT /api/sagas/{id}/order`
- `GET /api/metadata/search?provider=anilist|jikan|tmdb|jellyfin&q=...`
- `GET /api/metadata/suggest-saga?title=...`
- `GET /api/recommendations`, `GET /api/roulette`, `GET /api/stats`, `GET /api/health`

La documentación interactiva de FastAPI está en `http://127.0.0.1:8000/docs`.

## Notas de diseño

- No hay rachas, objetivos diarios ni alertas consecutivas.
- La API key de Jellyfin y la clave de TMDB se consultan solo desde Python.
- Las integraciones externas enriquecen la ficha; siempre puedes corregirla o crearla manualmente.
- Jellyfin se usa solo para lectura. La aplicación no intenta sincronizar el progreso de reproducción de vuelta al servidor.
- La API está pensada para un entorno privado de uso personal. No hay autenticación de usuario, protección CSRF ni cuotas por cuenta; no la expongas a Internet público.

## Comprobación rápida

Con el entorno virtual activado y las dependencias instaladas, ejecuta:

```bash
python scripts/smoke_test.py
```

La prueba usa una base SQLite temporal; no modifica tu biblioteca real.
