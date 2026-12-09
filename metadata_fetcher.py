"""Adaptadores de metadatos externos. Las claves permanecen únicamente en backend."""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

import httpx

from .config import JELLYFIN_API_KEY, JELLYFIN_URL, JELLYFIN_USER_ID, TMDB_API_KEY, jellyfin_auth_headers

ANILIST_URL = "https://graphql.anilist.co"
JIKAN_URL = "https://api.jikan.moe/v4"
TMDB_URL = "https://api.themoviedb.org/3"
TIMEOUT = httpx.Timeout(18.0, connect=8.0)


def _safe_int(value: Any, default: int = 1) -> int:
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return default


def _duration_from_text(value: str | None) -> float:
    if not value:
        return 24.0
    hours = re.search(r"(\d+(?:\.\d+)?)\s*(?:hr|hour|hours|h)\b", value, re.I)
    minutes = re.search(r"(\d+(?:\.\d+)?)\s*(?:min|m)\b", value, re.I)
    if hours or minutes:
        return (float(hours.group(1)) * 60 if hours else 0) + (float(minutes.group(1)) if minutes else 0)
    return 24.0


def _clean_html(value: str | None) -> str:
    if not value:
        return ""
    text = re.sub(r"<br\s*/?>", "\n", value, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _normalize_result(
    *, title: str, original_title: str = "", kind: str = "series", total_units: int = 1,
    duration: float = 24, synopsis: str = "", poster_url: str = "", genres: list[str] | None = None,
    source: str, external_id: str, pause_seconds: int = 0, current_unit: int = 1, source_url: str = "",
) -> dict:
    return {
        "title": (title or "Título sin nombre").strip(),
        "original_title": (original_title or "").strip(),
        "kind": kind if kind in {"series", "season", "movie", "ova", "special"} else "series",
        "total_units": _safe_int(total_units),
        "unit_duration_minutes": max(0.0, float(duration or 0)),
        "synopsis": _clean_html(synopsis),
        "poster_url": poster_url or "",
        "genres": genres or [],
        "source": source,
        "external_id": str(external_id or ""),
        "pause_seconds": max(0, int(pause_seconds or 0)),
        "current_unit": _safe_int(current_unit),
        "source_url": source_url or "",
    }


async def search_anilist(query: str, limit: int = 8) -> list[dict]:
    gql = """
    query ($search: String!, $perPage: Int!) {
      Page(perPage: $perPage) {
        media(search: $search, type: ANIME, isAdult: false, sort: SEARCH_MATCH) {
          id
          idMal
          title { romaji english native }
          format
          episodes
          duration
          description(asHtml: false)
          genres
          coverImage { large }
          siteUrl
        }
      }
    }
    """
    async with httpx.AsyncClient(timeout=TIMEOUT, headers={"User-Agent": "MediaSuperApp/1.0"}) as client:
        response = await client.post(ANILIST_URL, json={"query": gql, "variables": {"search": query, "perPage": min(max(limit, 1), 15)}})
        response.raise_for_status()
        payload = response.json()
    if payload.get("errors"):
        raise RuntimeError(payload["errors"][0].get("message", "AniList devolvió un error"))
    results = []
    for item in payload.get("data", {}).get("Page", {}).get("media", []):
        titles = item.get("title") or {}
        fmt = (item.get("format") or "TV").upper()
        kind = "movie" if fmt == "MOVIE" else "ova" if fmt in {"OVA", "ONA"} else "special" if fmt in {"SPECIAL", "MUSIC"} else "series"
        results.append(_normalize_result(
            title=titles.get("english") or titles.get("romaji") or titles.get("native") or "Anime",
            original_title=titles.get("native") or titles.get("romaji") or "",
            kind=kind,
            total_units=1 if kind == "movie" else item.get("episodes") or 1,
            duration=item.get("duration") or (100 if kind == "movie" else 24),
            synopsis=item.get("description") or "",
            poster_url=(item.get("coverImage") or {}).get("large", ""),
            genres=item.get("genres") or [], source="anilist", external_id=item.get("id"),
            source_url=item.get("siteUrl", ""),
        ))
    return results


async def search_jikan(query: str, limit: int = 8) -> list[dict]:
    async with httpx.AsyncClient(timeout=TIMEOUT, headers={"User-Agent": "MediaSuperApp/1.0 (personal library)"}) as client:
        response = await client.get(f"{JIKAN_URL}/anime", params={"q": query, "limit": min(max(limit, 1), 15), "sfw": "true"})
        response.raise_for_status()
        payload = response.json()
    results = []
    for item in payload.get("data", []):
        anime_type = (item.get("type") or "TV").upper()
        kind = "movie" if anime_type == "MOVIE" else "ova" if anime_type in {"OVA", "ONA"} else "special" if "SPECIAL" in anime_type else "series"
        images = item.get("images") or {}
        poster = ((images.get("webp") or {}).get("large_image_url")
                  or (images.get("jpg") or {}).get("large_image_url") or "")
        genres = [genre.get("name", "") for genre in item.get("genres", []) if genre.get("name")]
        results.append(_normalize_result(
            title=item.get("title") or item.get("title_english") or "Anime",
            original_title=item.get("title_japanese") or "",
            kind=kind,
            total_units=1 if kind == "movie" else item.get("episodes") or 1,
            duration=_duration_from_text(item.get("duration")) if kind != "movie" else _duration_from_text(item.get("duration")),
            synopsis=item.get("synopsis") or "", poster_url=poster, genres=genres,
            source="jikan", external_id=item.get("mal_id"), source_url=item.get("url", ""),
        ))
    return results


async def search_tmdb(query: str, limit: int = 8) -> list[dict]:
    if not TMDB_API_KEY:
        raise ValueError("TMDB no está configurado. Añade TMDB_API_KEY en .env.")
    async with httpx.AsyncClient(timeout=TIMEOUT, headers={"Accept": "application/json"}) as client:
        response = await client.get(f"{TMDB_URL}/search/multi", params={"api_key": TMDB_API_KEY, "query": query, "include_adult": "false", "language": "es-MX", "page": 1})
        response.raise_for_status()
        payload = response.json()
        items = [item for item in payload.get("results", []) if item.get("media_type") in {"movie", "tv"}][:min(max(limit, 1), 12)]
        results = []
        for item in items:
            media_type = item.get("media_type")
            kind = "movie" if media_type == "movie" else "series"
            details = item
            endpoint = "movie" if media_type == "movie" else "tv"
            detail_response = await client.get(
                f"{TMDB_URL}/{endpoint}/{item['id']}",
                params={"api_key": TMDB_API_KEY, "language": "es-MX"},
            )
            if detail_response.is_success:
                details = detail_response.json()
            if kind == "movie":
                total_units = 1
                duration = details.get("runtime") or 100
                title = item.get("title") or item.get("original_title") or "Película"
                original = item.get("original_title") or ""
            else:
                total_units = details.get("number_of_episodes") or 1
                runtime_list = details.get("episode_run_time") or []
                duration = (sum(runtime_list) / len(runtime_list)) if runtime_list else 24
                title = item.get("name") or item.get("original_name") or "Serie"
                original = item.get("original_name") or ""
            poster_path = item.get("poster_path")
            genres = [genre.get("name", "") for genre in details.get("genres", []) if genre.get("name")]
            results.append(_normalize_result(
                title=title, original_title=original, kind=kind, total_units=total_units,
                duration=duration, synopsis=item.get("overview") or details.get("overview") or "",
                poster_url=f"https://image.tmdb.org/t/p/w500{poster_path}" if poster_path else "",
                genres=genres, source="tmdb", external_id=item.get("id"),
                source_url=f"https://www.themoviedb.org/{endpoint}/{item.get('id')}",
            ))
    return results


async def _jellyfin_item_to_result(client: httpx.AsyncClient, item: dict) -> dict:
    item_type = item.get("Type", "")
    item_id = str(item.get("Id", ""))
    current_unit = 1
    episodes = []
    if item_type == "Movie":
        kind, units = "movie", 1
    elif item_type == "Episode":
        kind, units = "special", 1
    elif item_type == "Season":
        kind = "season"
        episode_params = {"ParentId": item_id, "IncludeItemTypes": "Episode", "Recursive": "false", "Fields": "RunTimeTicks,UserData,IndexNumber", "EnableUserData": "true"}
        if JELLYFIN_USER_ID:
            episode_params["userId"] = JELLYFIN_USER_ID
        season_response = await client.get(f"{JELLYFIN_URL}/Items", params=episode_params)
        if season_response.is_success:
            episodes = season_response.json().get("Items", [])
        units = len(episodes) or _safe_int(item.get("ChildCount"), 1)
    else:
        kind = "series"
        episode_params = {"Fields": "RunTimeTicks,UserData,IndexNumber,ParentIndexNumber", "EnableUserData": "true"}
        if JELLYFIN_USER_ID:
            episode_params["userId"] = JELLYFIN_USER_ID
        episode_response = await client.get(f"{JELLYFIN_URL}/Shows/{item_id}/Episodes", params=episode_params)
        if episode_response.is_success:
            episodes = episode_response.json().get("Items", [])
        units = len(episodes) or _safe_int(item.get("ChildCount"), 1)
    episodes.sort(key=lambda ep: (ep.get("ParentIndexNumber") or 0, ep.get("IndexNumber") or 0))
    ticks = (item.get("UserData") or {}).get("PlaybackPositionTicks", 0)
    pause_seconds = int(ticks / 10_000_000) if ticks else 0
    runtime_ticks = item.get("RunTimeTicks") or 0
    duration = runtime_ticks / 10_000_000 / 60 if runtime_ticks else 24
    if episodes and kind in {"series", "season"}:
        active_episode = next((ep for ep in episodes if (ep.get("UserData") or {}).get("PlaybackPositionTicks", 0) > 0 and not (ep.get("UserData") or {}).get("Played", False)), None)
        if active_episode:
            current_unit = episodes.index(active_episode) + 1
            active_ticks = (active_episode.get("UserData") or {}).get("PlaybackPositionTicks", 0)
            pause_seconds = int(active_ticks / 10_000_000)
            episode_runtime = active_episode.get("RunTimeTicks") or 0
            if episode_runtime:
                duration = episode_runtime / 10_000_000 / 60
    if item_type == "Episode" and JELLYFIN_USER_ID:
        detail = await client.get(f"{JELLYFIN_URL}/Users/{JELLYFIN_USER_ID}/Items/{item_id}")
        if detail.is_success:
            data = detail.json()
            ticks = (data.get("UserData") or {}).get("PlaybackPositionTicks", ticks)
            pause_seconds = int(ticks / 10_000_000) if ticks else pause_seconds
    image_tag = item.get("ImageTags") or {}
    poster = f"/api/jellyfin/images/{quote(item_id)}" if image_tag.get("Primary") else ""
    genres = item.get("Genres") or []
    return _normalize_result(
        title=item.get("Name") or "Elemento Jellyfin", original_title="", kind=kind,
        total_units=units, current_unit=current_unit, duration=duration, synopsis=item.get("Overview") or "",
        poster_url=poster, genres=genres, source="jellyfin", external_id=item_id,
        pause_seconds=pause_seconds, source_url=f"{JELLYFIN_URL}/web/index.html#!/details?id={quote(item_id)}",
    )


async def search_jellyfin(query: str, limit: int = 12) -> list[dict]:
    if not JELLYFIN_API_KEY:
        raise ValueError("Jellyfin no está configurado. Añade JELLYFIN_API_KEY en .env.")
    headers = jellyfin_auth_headers()
    params: dict[str, Any] = {
        "SearchTerm": query,
        "IncludeItemTypes": "Series,Movie,Season,Episode",
        "Recursive": "true",
        "Limit": min(max(limit, 1), 30),
        "Fields": "Overview,Genres,RunTimeTicks,ChildCount,UserData,ProviderIds,ImageTags",
        "EnableUserData": "true",
    }
    if JELLYFIN_USER_ID:
        params["UserId"] = JELLYFIN_USER_ID
    async with httpx.AsyncClient(timeout=TIMEOUT, headers=headers) as client:
        response = await client.get(f"{JELLYFIN_URL}/Items", params=params)
        response.raise_for_status()
        items = response.json().get("Items", [])
        results = []
        for item in items:
            results.append(await _jellyfin_item_to_result(client, item))
    return results


PROVIDERS = {
    "anilist": search_anilist,
    "jikan": search_jikan,
    "tmdb": search_tmdb,
    "jellyfin": search_jellyfin,
}


async def search_metadata(provider: str, query: str, limit: int = 8) -> list[dict]:
    provider = provider.lower().strip()
    if provider not in PROVIDERS:
        raise ValueError("Proveedor desconocido. Usa anilist, jikan, tmdb o jellyfin.")
    if not query.strip():
        raise ValueError("Escribe un título para buscar")
    return await PROVIDERS[provider](query.strip(), limit)
