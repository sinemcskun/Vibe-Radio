#!/usr/bin/env python3
"""vibe-radio komut satırı.

Örnekler:
  python radio.py make "Massive Attack - Teardrop" "Portishead - Roads"
  python radio.py make "Massive Attack - Teardrop" "Portishead - Roads" --vibe "dark rainy night trip-hop"
  python radio.py make https://open.spotify.com/track/... "Bonobo - Kerala" --count 40 --no-spotify
  python radio.py rate          # son listedeki parçaları beğen / beğenme
"""
import argparse
import re
import sys
from datetime import datetime

from vibe_radio import deezer
from vibe_radio.config import settings
from vibe_radio.models import Track
from vibe_radio.recommend import build_target, gather, score, select
from vibe_radio.store import Store

HISTORY_WEIGHT = 0.5  # Spotify geçmişinden gelen "örtük beğeni" ağırlığı (senin 👍'ün = 1.0)


def get_spotify():
    if not settings.has_spotify:
        return None
    from vibe_radio.spotify import Spotify

    return Spotify(settings.spotify_client_id, settings.spotify_client_secret, settings.spotify_redirect_uri)


def resolver(store: Store):
    def resolve(artist: str, title: str) -> Track | None:
        q = f"{artist.lower()}|{title.lower()}"
        cached = store.cached_lookup(q)
        if cached is not False:
            return store.load_track(cached) if cached else None
        try:
            t = deezer.search_track(artist, title)
        except deezer.DeezerError:
            t = None
        if t:
            store.save_track(t)
        store.save_lookup(q, t.id if t else None)
        return t

    return resolve


def parse_seed(raw: str, sp, resolve) -> Track | None:
    m = re.search(r"deezer\.com/(?:\w+/)?track/(\d+)", raw)
    if m:
        return deezer.get_track(int(m.group(1)))
    if "spotify.com/track" in raw or raw.startswith("spotify:track:"):
        if not sp:
            sys.exit("Spotify linki için .env içine Spotify anahtarlarını yaz (ya da 'Sanatçı - Parça' biçimini kullan).")
        artist, title = sp.track_by_url(raw)
        return resolve(artist, title)
    if " - " in raw:
        artist, title = raw.split(" - ", 1)
        return resolve(artist.strip(), title.strip())
    return resolve("", raw.strip())


def embed_all(tracks, store: Store, embedder, label: str):
    emb = {}
    todo = [t for t in tracks if store.get_embedding(t.id) is None and t.preview]
    if todo:
        print(f"• {label}: {len(todo)} parça analiz ediliyor (sonra önbellekten gelir)…")
    for i, t in enumerate(tracks):
        v = store.get_embedding(t.id)
        if v is None and t.preview:
            if (i + 1) % 25 == 0:
                print(f"  {i + 1}/{len(tracks)}")
            v = embedder.audio(t.preview)
            if v is not None:
                store.put_embedding(t.id, v)
        if v is not None:
            emb[t.id] = v
    return emb


def cmd_make(args):
    store = Store(settings.data_dir / "vibe_radio.db")
    sp = None if args.no_spotify else get_spotify()
    if not args.no_spotify and not sp:
        print("(Spotify anahtarı yok: liste sadece ekrana yazılacak. .env dosyasına bak.)")
    resolve = resolver(store)

    seeds = []
    for raw in args.seeds:
        t = parse_seed(raw, sp, resolve)
        if not t:
            print(f"! Bulunamadı, atlanıyor: {raw}")
            continue
        seeds.append(t)
        print(f"✓ Tohum: {t.label()}")
    if not seeds:
        sys.exit("Hiç tohum parça bulunamadı.")

    lastfm_similar = None
    if settings.has_lastfm:
        from vibe_radio import lastfm

        lastfm_similar = lambda a, t: lastfm.similar_tracks(settings.lastfm_api_key, a, t)  # noqa: E731

    cands = gather(seeds, deezer, lastfm_similar=lastfm_similar, resolve=resolve)
    pool = sorted(cands.values(), key=lambda c: c.collab, reverse=True)[: args.pool]
    cands = {c.track.id: c for c in pool}
    print(f"• {len(cands)} aday")

    from vibe_radio.embed import ClapEmbedder

    embedder = ClapEmbedder(settings.clap_model)

    seed_emb = embed_all(seeds, store, embedder, "Tohumlar")
    text_vec = embedder.text(args.vibe) if args.vibe else None
    target = build_target(list(seed_emb.values()), text_vec)
    if target is None:
        sys.exit("Tohumların önizlemesi yok ve --vibe verilmedi; benzerlik ölçülemiyor.")

    # Kişisel zevk: Spotify geçmişi (örtük, düşük ağırlık) + senin 👍/👎'lerin
    if sp and not args.no_history:
        hist = [resolve(a, t) for a, t in sp.taste_tracks()]
        for t in filter(None, hist):
            store.save_track(t)
            store.rate_if_unrated(t.id, +1, HISTORY_WEIGHT)

    fb = store.feedback()
    fb_tracks = [store.load_track(tid) for tid, _, _ in fb]
    fb_emb = embed_all([t for t in fb_tracks if t], store, embedder, "Zevk profili")
    likes = [(fb_emb[tid], w) for tid, r, w in fb if r > 0 and tid in fb_emb]
    dislikes = [(fb_emb[tid], w) for tid, r, w in fb if r < 0 and tid in fb_emb]

    emb = embed_all([c.track for c in cands.values()], store, embedder, "Adaylar")
    ranked = score(
        cands, emb, target, likes, dislikes,
        settings.weight_vibe, settings.weight_collab, settings.weight_taste,
    )
    disliked_ids = {tid for tid, r, _ in fb if r < 0}
    picked = select(ranked, args.count, settings.max_per_artist, emb, exclude_ids=disliked_ids)

    for t in [c.track for c in picked]:
        store.save_track(t)
    store.save_run([s.label() for s in seeds], [c.track.id for c in picked])

    print(f"\n{'#':>3}  {'puan':>5} {'vibe':>5} {'ortak':>5} {'zevk':>5}  parça")
    for i, c in enumerate(picked, 1):
        print(f"{i:>3}  {c.score:5.2f} {c.vibe:5.2f} {c.collab:5.2f} {c.taste:5.2f}  {c.track.label()}")

    if sp and picked:
        uris, missing = [], 0
        for c in picked:
            uri = sp.find_uri(c.track.artist, c.track.title, c.track.isrc)
            if uri:
                uris.append(uri)
            else:
                missing += 1
        name = args.name or f"vibe radio: {seeds[0].label()} ({datetime.now():%d.%m %H:%M})"
        desc = "Tohumlar: " + " / ".join(s.label() for s in seeds) + (f" | vibe: {args.vibe}" if args.vibe else "")
        url = sp.create_playlist(name, desc, uris)
        print(f"\n♫ Spotify listesi hazır ({len(uris)} parça, {missing} bulunamadı): {url}")
    print("\nDinledikten sonra: python radio.py rate")


def cmd_rate(args):
    store = Store(settings.data_dir / "vibe_radio.db")
    ids = store.last_run()
    if not ids:
        sys.exit("Henüz liste yok. Önce: python radio.py make ...")
    print("Her parça için: [b] beğendim, [s] sevmedim, [Enter] geç, [q] çık")
    for tid in ids:
        t = store.load_track(tid)
        if not t:
            continue
        ans = input(f"{t.label()}  > ").strip().lower()
        if ans == "q":
            break
        if ans == "b":
            store.rate(tid, +1)
        elif ans == "s":
            store.rate(tid, -1)
    print("Kaydedildi. Bir sonraki liste bunları dikkate alacak.")


def main():
    p = argparse.ArgumentParser(description="Tohum parçalardan vibe'a uygun çalma listesi")
    sub = p.add_subparsers(dest="cmd", required=True)

    m = sub.add_parser("make", help="liste oluştur")
    m.add_argument("seeds", nargs="+", help='"Sanatçı - Parça", Spotify ya da Deezer parça linki')
    m.add_argument("--vibe", help='metinle vibe tarifi, ör. "melancholic late night synth"')
    m.add_argument("--count", type=int, default=30)
    m.add_argument("--pool", type=int, default=250, help="ses analizine girecek en fazla aday")
    m.add_argument("--name", help="Spotify liste adı")
    m.add_argument("--no-spotify", action="store_true", help="Spotify'a kaydetme, sadece yazdır")
    m.add_argument("--no-history", action="store_true", help="Spotify dinleme geçmişini kullanma")
    m.set_defaults(func=cmd_make)

    r = sub.add_parser("rate", help="son listeyi puanla")
    r.set_defaults(func=cmd_rate)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
