import numpy as np

from vibe_radio.models import Track, normalize
from vibe_radio.recommend import build_target, gather, score, select, unit


def T(i, artist="A", title=None, preview="p"):
    return Track(id=i, title=title or f"song{i}", artist=artist, artist_id=hash(artist) % 1000, preview=preview)


class FakeDeezer:
    def __init__(self):
        self.radio = {}
        self.related = {}
        self.top = {}

    def artist_radio(self, aid, limit):
        return self.radio.get(aid, [])

    def related_artists(self, aid, limit):
        return self.related.get(aid, [])

    def artist_top(self, aid, limit):
        return self.top.get(aid, [])[:limit]


def test_normalize_strips_versions():
    assert normalize("Teardrop (Remastered 2019)") == normalize("Teardrop - Live")
    assert normalize("Beyoncé") == "beyonce"


def test_gather_removes_seed_and_normalizes_collab():
    seed = T(1, "Seed")
    dz = FakeDeezer()
    dz.radio[seed.artist_id] = [T(1, "Seed"), T(2, "X"), T(3, "Y")]
    dz.related[seed.artist_id] = [{"id": 77}]
    dz.top[77] = [T(2, "X")]
    c = gather([seed], dz)
    assert 1 not in c
    assert max(x.collab for x in c.values()) == 1.0
    assert c[2].sources == {"deezer-radio", "related-artist"}
    assert c[2].collab > c[3].collab


def test_gather_uses_lastfm_resolver():
    seed = T(1, "Seed")
    dz = FakeDeezer()
    sim = lambda a, t: [("Z", "zz", 0.9)]  # noqa: E731
    res = lambda a, t: T(9, a, t)  # noqa: E731
    c = gather([seed], dz, lastfm_similar=sim, resolve=res)
    assert 9 in c and "lastfm" in c[9].sources


def test_vibe_dominates_when_weighted():
    seed_vec = unit(np.array([1, 0, 0]))
    from vibe_radio.models import Candidate

    cands = {
        2: Candidate(T(2, "B"), collab=1.0),  # popular but wrong vibe
        3: Candidate(T(3, "C"), collab=0.2),  # right vibe
    }
    emb = {2: np.array([0, 1, 0]), 3: np.array([0.95, 0.05, 0])}
    ranked = score(cands, emb, seed_vec, [], [], 0.6, 0.25, 0.15)
    assert ranked[0].track.id == 3


def test_dislikes_push_down():
    from vibe_radio.models import Candidate

    target = unit(np.array([1, 1, 0]))
    cands = {2: Candidate(T(2, "B")), 3: Candidate(T(3, "C"))}
    emb = {2: np.array([1, 0.9, 0]), 3: np.array([0.9, 1, 0])}
    disliked = [(np.array([1, 0.9, 0]), 1.0)]
    ranked = score(cands, emb, target, [], disliked, 0.2, 0.0, 0.8)
    assert ranked[0].track.id == 3


def test_tracks_without_audio_are_dropped():
    from vibe_radio.models import Candidate

    cands = {2: Candidate(T(2, "B", preview="")), 3: Candidate(T(3, "C"))}
    ranked = score(cands, {3: np.array([1.0, 0])}, unit(np.array([1.0, 0])), [], [], 1, 0, 0)
    assert [c.track.id for c in ranked] == [3]


def test_select_artist_cap_and_dedup():
    from vibe_radio.models import Candidate

    ranked = [
        Candidate(T(1, "A", "x")),
        Candidate(T(2, "A", "y")),
        Candidate(T(3, "A", "z")),  # third by A -> capped
        Candidate(T(4, "B", "x (Live)")),
        Candidate(T(5, "B", "x")),  # same song as 4 -> dedup
        Candidate(T(6, "C", "q")),
    ]
    emb = {i: unit(np.random.default_rng(i).normal(size=8)) for i in range(1, 7)}
    picked = select(ranked, 10, 2, emb, exclude_ids={6})
    assert [c.track.id for c in picked] == [1, 2, 4]


def test_build_target_mixes_text():
    t = build_target([np.array([1.0, 0])], np.array([0, 1.0]), 0.5)
    assert np.allclose(t, unit(np.array([1.0, 1.0])))
    assert build_target([], None) is None
