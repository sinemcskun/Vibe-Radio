"""Spotify: login (spotipy handles OAuth + token refresh), taste history, playlist creation.

Uses the post-February-2026 endpoints directly: POST /me/playlists and POST /playlists/{id}/items.
"""
import re

import requests
from spotipy.oauth2 import SpotifyOAuth

from .config import ROOT
from .models import normalize

API = "https://api.spotify.com/v1"
SCOPES = "playlist-modify-private playlist-modify-public user-top-read user-library-read"


class Spotify:
    def __init__(self, client_id: str, client_secret: str, redirect_uri: str):
        self.auth = SpotifyOAuth(
            client_id=client_id,
            client_secret=client_secret,
            redirect_uri=redirect_uri,
            scope=SCOPES,
            cache_path=str(ROOT / ".spotify_cache"),
            open_browser=True,
        )

    def _headers(self) -> dict:
        token = self.auth.get_access_token(as_dict=False)
        return {"Authorization": f"Bearer {token}"}

    def _req(self, method: str, path: str, **kw) -> dict:
        resp = requests.request(method, f"{API}{path}", headers=self._headers(), timeout=20, **kw)
        if resp.status_code >= 400:
            raise RuntimeError(f"Spotify {method} {path}: {resp.status_code} {resp.text[:200]}")
        return resp.json() if resp.content else {}

    # --- reading ----------------------------------------------------------
    def track_by_url(self, url: str) -> tuple[str, str]:
        m = re.search(r"track[/:]([A-Za-z0-9]{22})", url)
        if not m:
            raise ValueError(f"Spotify parça linki anlaşılamadı: {url}")
        t = self._req("GET", f"/tracks/{m.group(1)}")
        return t["artists"][0]["name"], t["name"]

    def taste_tracks(self, limit: int = 30) -> list[tuple[str, str]]:
        """Your top + recently saved tracks as (artist, title). Silently skips endpoints that are unavailable."""
        out: list[tuple[str, str]] = []
        for path, key in (("/me/top/tracks?time_range=medium_term", None), ("/me/tracks", "track")):
            try:
                data = self._req("GET", path, params={"limit": min(limit, 50)})
            except RuntimeError as exc:
                print(f"  (Spotify geçmişi atlandı: {path} -> {str(exc)[:80]})")
                continue
            for item in data.get("items", []):
                t = item[key] if key else item
                if t and t.get("artists"):
                    out.append((t["artists"][0]["name"], t["name"]))
        return out

    def find_uri(self, artist: str, title: str, isrc: str = "") -> str | None:
        queries = ([f"isrc:{isrc}"] if isrc else []) + [f"track:{title} artist:{artist}", f"{artist} {title}"]
        want_t, want_a = normalize(title), normalize(artist)
        for q in queries:
            data = self._req("GET", "/search", params={"q": q, "type": "track", "limit": 10})
            items = data.get("tracks", {}).get("items", [])
            for it in items:
                names = [normalize(a["name"]) for a in it.get("artists", [])]
                if normalize(it["name"]) == want_t and want_a in names:
                    return it["uri"]
            if q.startswith("isrc:") and items:
                return items[0]["uri"]
        return None

    # --- writing ----------------------------------------------------------
    def create_playlist(self, name: str, description: str, uris: list[str], public: bool = False) -> str:
        pl = self._req(
            "POST", "/me/playlists", json={"name": name, "description": description[:300], "public": public}
        )
        for i in range(0, len(uris), 100):
            self._req("POST", f"/playlists/{pl['id']}/items", json={"uris": uris[i : i + 100]})
        return pl.get("external_urls", {}).get("spotify", pl["id"])
