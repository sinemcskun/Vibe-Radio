"""Local SQLite: embedding cache, likes/dislikes, last generated run."""
import json
import sqlite3
import time
from pathlib import Path

import numpy as np

from .models import Track

SCHEMA = """
CREATE TABLE IF NOT EXISTS embeddings (track_id INTEGER PRIMARY KEY, vec BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS tracks (track_id INTEGER PRIMARY KEY, json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS feedback (
    track_id INTEGER PRIMARY KEY, rating INTEGER NOT NULL, weight REAL NOT NULL DEFAULT 1.0, ts REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, seeds TEXT, track_ids TEXT);
CREATE TABLE IF NOT EXISTS lookups (query TEXT PRIMARY KEY, track_id INTEGER);
"""


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.executescript(SCHEMA)

    # --- tracks & lookups -------------------------------------------------
    def save_track(self, t: Track) -> None:
        self.db.execute("INSERT OR REPLACE INTO tracks VALUES (?, ?)", (t.id, json.dumps(t.__dict__)))
        self.db.commit()

    def load_track(self, track_id: int) -> Track | None:
        row = self.db.execute("SELECT json FROM tracks WHERE track_id=?", (track_id,)).fetchone()
        return Track(**json.loads(row[0])) if row else None

    def cached_lookup(self, query: str) -> int | None | bool:
        """Returns track id, None (looked up, not found) or False (never looked up)."""
        row = self.db.execute("SELECT track_id FROM lookups WHERE query=?", (query,)).fetchone()
        return False if row is None else row[0]

    def save_lookup(self, query: str, track_id: int | None) -> None:
        self.db.execute("INSERT OR REPLACE INTO lookups VALUES (?, ?)", (query, track_id))
        self.db.commit()

    # --- embeddings -------------------------------------------------------
    def get_embedding(self, track_id: int) -> np.ndarray | None:
        row = self.db.execute("SELECT vec FROM embeddings WHERE track_id=?", (track_id,)).fetchone()
        return np.frombuffer(row[0], dtype=np.float32) if row else None

    def put_embedding(self, track_id: int, vec: np.ndarray) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO embeddings VALUES (?, ?)", (track_id, vec.astype(np.float32).tobytes())
        )
        self.db.commit()

    # --- feedback ---------------------------------------------------------
    def rate(self, track_id: int, rating: int, weight: float = 1.0) -> None:
        """rating: +1 like, -1 dislike. Explicit ratings overwrite implicit ones."""
        self.db.execute(
            "INSERT OR REPLACE INTO feedback VALUES (?, ?, ?, ?)", (track_id, rating, weight, time.time())
        )
        self.db.commit()

    def rate_if_unrated(self, track_id: int, rating: int, weight: float) -> None:
        self.db.execute(
            "INSERT OR IGNORE INTO feedback VALUES (?, ?, ?, ?)", (track_id, rating, weight, time.time())
        )
        self.db.commit()

    def feedback(self) -> list[tuple[int, int, float]]:
        return self.db.execute("SELECT track_id, rating, weight FROM feedback").fetchall()

    # --- runs -------------------------------------------------------------
    def save_run(self, seeds: list[str], track_ids: list[int]) -> None:
        self.db.execute(
            "INSERT INTO runs (ts, seeds, track_ids) VALUES (?, ?, ?)",
            (time.time(), json.dumps(seeds), json.dumps(track_ids)),
        )
        self.db.commit()

    def last_run(self) -> list[int]:
        row = self.db.execute("SELECT track_ids FROM runs ORDER BY id DESC LIMIT 1").fetchone()
        return json.loads(row[0]) if row else []
