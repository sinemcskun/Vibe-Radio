"""Optional Last.fm source. Only used when LASTFM_API_KEY is set in .env."""
import requests

BASE = "https://ws.audioscrobbler.com/2.0/"


def similar_tracks(api_key: str, artist: str, title: str, limit: int = 50) -> list[tuple[str, str, float]]:
    """Returns (artist, title, match 0..1) tuples based on Last.fm listening data."""
    params = {
        "method": "track.getSimilar",
        "artist": artist,
        "track": title,
        "limit": limit,
        "autocorrect": 1,
        "api_key": api_key,
        "format": "json",
    }
    resp = requests.get(BASE, params=params, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    items = data.get("similartracks", {}).get("track", [])
    out = []
    for t in items:
        try:
            out.append((t["artist"]["name"], t["name"], float(t.get("match", 0))))
        except (KeyError, TypeError, ValueError):
            continue
    return out
