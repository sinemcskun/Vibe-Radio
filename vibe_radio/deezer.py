"""Deezer public API: no key needed. Used for search, related artists, artist radio and 30s previews."""
import time

import requests

from .models import Track

BASE = "https://api.deezer.com"
_session = requests.Session()
_last_call = 0.0
_MIN_INTERVAL = 0.11  # Deezer allows ~50 requests / 5 s


class DeezerError(RuntimeError):
    pass


def _get(path: str, params: dict | None = None, retries: int = 3) -> dict:
    global _last_call
    for attempt in range(retries):
        wait = _MIN_INTERVAL - (time.monotonic() - _last_call)
        if wait > 0:
            time.sleep(wait)
        _last_call = time.monotonic()
        resp = _session.get(f"{BASE}{path}", params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        err = data.get("error") if isinstance(data, dict) else None
        if not err:
            return data
        if err.get("code") == 4:  # quota exceeded
            time.sleep(2 + attempt * 2)
            continue
        if err.get("code") == 800:  # no data
            return {"data": []}
        raise DeezerError(f"{path}: {err}")
    raise DeezerError(f"{path}: kota aşıldı, sonra tekrar dene")


def _to_track(item: dict) -> Track:
    artist = item.get("artist") or {}
    return Track(
        id=int(item["id"]),
        title=item.get("title_short") or item.get("title", ""),
        artist=artist.get("name", ""),
        artist_id=int(artist.get("id", 0)),
        preview=item.get("preview", "") or "",
        link=item.get("link", "") or "",
        isrc=item.get("isrc", "") or "",
    )


def search_track(artist: str, title: str) -> Track | None:
    queries = [f'artist:"{artist}" track:"{title}"', f"{artist} {title}"] if artist else [title]
    for q in queries:
        data = _get("/search", {"q": q, "limit": 5})
        items = [i for i in data.get("data", []) if i.get("type", "track") == "track"]
        if items:
            return _to_track(items[0])
    return None


def get_track(track_id: int) -> Track:
    return _to_track(_get(f"/track/{track_id}"))


def related_artists(artist_id: int, limit: int = 20) -> list[dict]:
    return _get(f"/artist/{artist_id}/related", {"limit": limit}).get("data", [])


def artist_top(artist_id: int, limit: int = 5) -> list[Track]:
    return [_to_track(i) for i in _get(f"/artist/{artist_id}/top", {"limit": limit}).get("data", [])]


def artist_radio(artist_id: int, limit: int = 40) -> list[Track]:
    return [_to_track(i) for i in _get(f"/artist/{artist_id}/radio", {"limit": limit}).get("data", [])]
