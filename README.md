# Vibe Radio

Give it 2–3 tracks you love and get back a playlist that matches their **vibe**, saved straight to Spotify.

How it differs from Spotify's song radio: candidates come from "people who listened to this also listened to"
data (Deezer, optionally Last.fm), but the ranking is driven by **how the tracks actually sound**. Each candidate's
30-second preview is run through a CLAP model trained on music and compared with your seed tracks. As you give
👍/👎 feedback, your personal taste is factored in too.

```
score = 0.60 × vibe (audio similarity) + 0.25 × co-listening + 0.15 × your taste
```
The weights can be changed in `.env`.

---

## 1. Keys: one file, `.env`

```bash
cp .env.example .env
```
Open `.env` and fill in the **two lines starting with `BURAYA_`** ("put it here"):

| Line | Where to get it |
|---|---|
| `SPOTIFY_CLIENT_ID=` | [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard) → **Create app** → the app's **Settings** page |
| `SPOTIFY_CLIENT_SECRET=` | Same page, **View client secret** |
| `LASTFM_API_KEY=` | **Leave empty.** Optional; add one later if you create a Last.fm account. |

When creating the Spotify app:
- Set the **Redirect URI** to exactly `http://127.0.0.1:8888/callback` (`localhost` is not accepted).
- Under **Which API/SDKs**, tick **Web API**.
- Development Mode requires the app owner to have **Spotify Premium**.

`.env` is listed in `.gitignore`, so it **never** goes to GitHub. Only `.env.example` is committed.

> It also works without Spotify keys: with `--no-spotify` the playlist is printed to the terminal with Deezer links.

## 2. Installation

Requires Python 3.10+ and [ffmpeg](https://ffmpeg.org/download.html) (fallback mp3 decoder; macOS: `brew install ffmpeg`).

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```
On the first run the audio model (~800 MB) is downloaded. After that it loads from the local cache.

## 3. Usage

```bash
python radio.py make "Massive Attack - Teardrop" "Portishead - Roads" "Mazzy Star - Fade Into You"
```
- Spotify or Deezer track links also work as seeds.
- `--vibe "melancholic rainy night, slow"`: describe the vibe in words as well.
- `--count 40`: playlist length (default 30).
- `--no-spotify`: don't save to Spotify, just print.
- `--no-history`: don't use your Spotify listening history in the taste profile.

The first `make` opens a browser window to ask for Spotify permission (once only). The first playlist takes a few
minutes because ~250 tracks are analysed. Analyses are cached in `data/`, so later playlists are much faster.

After listening:
```bash
python radio.py rate     # [b] liked  [s] disliked  [Enter] skip  [q] quit
```
Tracks you disliked won't come back, and tracks that sound like them are ranked lower.

## 4. Pushing to GitHub

Create an **empty** repository (no README) at [github.com/new](https://github.com/new), e.g. `vibe-radio`, Private.

```bash
cd vibe-radio
git remote add origin https://github.com/YOUR_USERNAME/vibe-radio.git
git push -u origin main
```
Or in one line with the GitHub CLI: `gh repo create vibe-radio --private --source . --push`

GitHub Actions runs the tests on every push (`.github/workflows/tests.yml`).

Before your first push, make sure your keys aren't included: `.env` must **not** appear in `git status`.

## How it works

1. **Candidates** (`vibe_radio/recommend.py → gather`): for each seed, the Deezer artist radio, top tracks of
   related artists and, if a key is set, Last.fm `track.getSimilar`. Their combined weight is the co-listening score.
2. **Vibe** (`embed.py`): previews are turned into vectors with `laion/larger_clap_music`. The target is the average
   of the seed vectors. If you pass `--vibe`, the text vector is blended in at 30%.
3. **Taste**: tracks you liked (weight 1.0) and your Spotify top/saved tracks (weight 0.5) form one centre. Tracks you
   disliked form another. A candidate scores higher the closer it is to the first and the further from the second.
4. **Selection**: at most 2 tracks per artist. Remaster/live versions of the same song and near-identical audio
   duplicates are removed.

## Limitations
- Tracks without a Deezer preview can't be analysed and are left out.
- Spotify search returns at most 10 results per query. Tracks that can't be matched aren't added, and the count of
  unmatched tracks is printed.
- The command-line messages are in Turkish.
- Tests: `pip install -r requirements-dev.txt && pytest`