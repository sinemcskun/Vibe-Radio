"""Reads settings from .env. All keys live in one place: .env (see .env.example)."""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

PLACEHOLDER_PREFIX = "BURAYA_"


def _get(name: str, default: str = "") -> str:
    value = os.getenv(name, default).strip()
    if value.startswith(PLACEHOLDER_PREFIX):
        return ""
    return value


def _float(name: str, default: float) -> float:
    raw = _get(name)
    try:
        return float(raw) if raw else default
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    spotify_client_id: str = _get("SPOTIFY_CLIENT_ID")
    spotify_client_secret: str = _get("SPOTIFY_CLIENT_SECRET")
    spotify_redirect_uri: str = _get("SPOTIFY_REDIRECT_URI", "http://127.0.0.1:8888/callback")
    lastfm_api_key: str = _get("LASTFM_API_KEY")
    weight_vibe: float = _float("WEIGHT_VIBE", 0.6)
    weight_collab: float = _float("WEIGHT_COLLAB", 0.25)
    weight_taste: float = _float("WEIGHT_TASTE", 0.15)
    max_per_artist: int = int(_float("MAX_PER_ARTIST", 2))
    clap_model: str = _get("CLAP_MODEL", "laion/larger_clap_music")
    data_dir: Path = ROOT / "data"

    @property
    def has_spotify(self) -> bool:
        return bool(self.spotify_client_id and self.spotify_client_secret)

    @property
    def has_lastfm(self) -> bool:
        return bool(self.lastfm_api_key)


settings = Settings()
