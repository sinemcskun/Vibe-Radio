"""Candidate gathering, scoring and selection.

score = W_VIBE * vibe (audio similarity to your seeds)
      + W_COLLAB * collab (listening-data similarity: Deezer radio/related artists, Last.fm)
      + W_TASTE * taste (closeness to tracks you liked, distance from ones you disliked)
"""
from __future__ import annotations

from typing import Callable, Iterable

import numpy as np

from .models import Candidate, Track


# ---------------------------------------------------------------- math helpers
def unit(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, dtype=np.float32).reshape(-1)
    n = np.linalg.norm(v)
    return v / n if n > 0 else v


def centroid(vecs: Iterable[np.ndarray], weights: Iterable[float] | None = None) -> np.ndarray | None:
    vecs = [unit(v) for v in vecs]
    if not vecs:
        return None
    w = np.ones(len(vecs)) if weights is None else np.asarray(list(weights), dtype=np.float32)
    return unit(np.average(np.stack(vecs), axis=0, weights=w))


def minmax(values: dict[int, float]) -> dict[int, float]:
    if not values:
        return {}
    lo, hi = min(values.values()), max(values.values())
    if hi - lo < 1e-9:
        return {k: 0.5 for k in values}
    return {k: (v - lo) / (hi - lo) for k, v in values.items()}


def build_target(seed_vecs: list[np.ndarray], text_vec: np.ndarray | None, text_weight: float = 0.3):
    c = centroid(seed_vecs)
    if c is None:
        return text_vec
    if text_vec is None:
        return c
    return unit((1 - text_weight) * c + text_weight * unit(text_vec))


# ---------------------------------------------------------------- gathering
def add(cands: dict[int, Candidate], t: Track, weight: float, source: str) -> None:
    c = cands.get(t.id)
    if c is None:
        c = cands[t.id] = Candidate(track=t)
    c.collab += weight
    c.sources.add(source)
    if not c.track.preview and t.preview:
        c.track.preview = t.preview


def gather(
    seeds: list[Track],
    dz,
    lastfm_similar: Callable[[str, str], list[tuple[str, str, float]]] | None = None,
    resolve: Callable[[str, str], Track | None] | None = None,
    related_limit: int = 15,
    lastfm_resolve_limit: int = 40,
) -> dict[int, Candidate]:
    cands: dict[int, Candidate] = {}
    for seed in seeds:
        print(f"• Adaylar toplanıyor: {seed.label()}")
        radio = dz.artist_radio(seed.artist_id, 40)
        for i, t in enumerate(radio):
            add(cands, t, 1.0 - 0.5 * i / max(len(radio), 1), "deezer-radio")

        related = dz.related_artists(seed.artist_id, related_limit)
        for r, art in enumerate(related):
            w = 0.8 * (1.0 - r / max(len(related), 1))
            for t in dz.artist_top(int(art["id"]), 4):
                add(cands, t, w, "related-artist")

        for t in dz.artist_top(seed.artist_id, 5):
            add(cands, t, 0.3, "seed-artist")

        if lastfm_similar and resolve:
            try:
                similar = lastfm_similar(seed.artist, seed.title)[:lastfm_resolve_limit]
            except Exception as exc:
                print(f"  (Last.fm atlandı: {exc})")
                similar = []
            for artist, title, match in similar:
                t = resolve(artist, title)
                if t:
                    add(cands, t, 1.2 * match, "lastfm")

    seed_ids = {s.id for s in seeds}
    seed_keys = {s.key for s in seeds}
    for tid in [k for k, c in cands.items() if k in seed_ids or c.track.key in seed_keys]:
        del cands[tid]

    top = max((c.collab for c in cands.values()), default=1.0) or 1.0
    for c in cands.values():
        c.collab /= top
    return cands


# ---------------------------------------------------------------- scoring
def score(
    cands: dict[int, Candidate],
    emb: dict[int, np.ndarray],
    target: np.ndarray | None,
    likes: list[tuple[np.ndarray, float]],
    dislikes: list[tuple[np.ndarray, float]],
    w_vibe: float,
    w_collab: float,
    w_taste: float,
    require_audio: bool = True,
) -> list[Candidate]:
    like_c = centroid([v for v, _ in likes], [w for _, w in likes]) if likes else None
    dis_c = centroid([v for v, _ in dislikes], [w for _, w in dislikes]) if dislikes else None

    raw_vibe, raw_taste = {}, {}
    for tid, c in cands.items():
        v = emb.get(tid)
        if v is None:
            continue
        v = unit(v)
        if target is not None:
            raw_vibe[tid] = float(v @ target)
        t = 0.0
        if like_c is not None:
            t += float(v @ like_c)
        if dis_c is not None:
            t -= float(v @ dis_c)
        raw_taste[tid] = t

    vibe_n = minmax(raw_vibe)
    taste_n = minmax(raw_taste) if (likes or dislikes) else {}

    out = []
    for tid, c in cands.items():
        if require_audio and tid not in emb:
            continue
        c.vibe = vibe_n.get(tid, 0.0)
        c.taste = taste_n.get(tid, 0.0)
        c.score = w_vibe * c.vibe + w_collab * c.collab + w_taste * c.taste
        out.append(c)
    return sorted(out, key=lambda c: c.score, reverse=True)


def select(
    ranked: list[Candidate],
    count: int,
    max_per_artist: int,
    emb: dict[int, np.ndarray],
    exclude_ids: set[int] = frozenset(),
    dup_threshold: float = 0.985,
) -> list[Candidate]:
    """Greedy pick with artist cap, version de-dup and near-identical-audio de-dup."""
    picked: list[Candidate] = []
    per_artist: dict[str, int] = {}
    keys: set[str] = set()
    for c in ranked:
        if len(picked) >= count:
            break
        t = c.track
        if t.id in exclude_ids or t.key in keys:
            continue
        artist = t.artist.lower()
        if per_artist.get(artist, 0) >= max_per_artist:
            continue
        v = emb.get(t.id)
        if v is not None and any(
            p.track.id in emb and float(unit(v) @ unit(emb[p.track.id])) > dup_threshold for p in picked
        ):
            continue
        picked.append(c)
        keys.add(t.key)
        per_artist[artist] = per_artist.get(artist, 0) + 1
    return picked
