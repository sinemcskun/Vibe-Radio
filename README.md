# vibe-radio

Sevdiğin 2-3 parçayı ver; aynı **vibe**'daki parçalardan bir çalma listesi çıksın ve Spotify'a kaydedilsin.

Spotify radyosundan farkı: adaylar "bunu dinleyen bunu da dinledi" verisinden gelir (Deezer, isteğe bağlı Last.fm), ama
sıralamayı **parçaların sesi** belirler. Her adayın 30 sn önizlemesi müzik için eğitilmiş bir CLAP modelinden geçer ve
senin tohum parçalarına ne kadar benzediği ölçülür. 👍/👎 verdikçe kişisel zevkin de hesaba girer.

```
puan = 0.60 × vibe (ses benzerliği) + 0.25 × ortak dinleme + 0.15 × senin zevkin
```
Ağırlıklar `.env` içinden değiştirilebilir.

---

## 1. Anahtarlar — sadece bir dosya: `.env`

```bash
cp .env.example .env
```
Sonra `.env` dosyasını aç ve **`BURAYA_` ile başlayan iki satırı** doldur:

| Satır | Nereden alınır |
|---|---|
| `SPOTIFY_CLIENT_ID=` | [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard) → **Create app** → uygulamanın **Settings** sayfası |
| `SPOTIFY_CLIENT_SECRET=` | Aynı sayfada **View client secret** |
| `LASTFM_API_KEY=` | **Boş bırak.** Last.fm hesabın olursa ileride ekleyebilirsin. |

Spotify'da uygulamayı oluştururken:
- **Redirect URI** alanına tam olarak `http://127.0.0.1:8888/callback` yaz (`localhost` kabul edilmiyor).
- **Which API/SDKs** kısmında **Web API**'yi işaretle.
- Geliştirme modu, uygulama sahibinin **Spotify Premium** olmasını istiyor.

`.env` dosyası `.gitignore` içinde, yani GitHub'a **gitmez**. Sadece `.env.example` gider.

> Spotify anahtarı olmadan da çalışır: `--no-spotify` ile liste ekrana yazılır (Deezer linkleriyle).

## 2. Kurulum

Python 3.10+ ve [ffmpeg](https://ffmpeg.org/download.html) (mp3 okumak için yedek; macOS: `brew install ffmpeg`).

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```
İlk çalıştırmada ses modeli (~800 MB) indirilir; sonra önbellekten gelir.

## 3. Kullanım

```bash
python radio.py make "Massive Attack - Teardrop" "Portishead - Roads" "Mazzy Star - Fade Into You"
```
- Spotify/Deezer parça linki de verebilirsin.
- `--vibe "melancholic rainy night, slow"`: vibe'ı kelimelerle de tarif et (İngilizce daha iyi çalışır).
- `--count 40`: liste uzunluğu (varsayılan 30).
- `--no-spotify`: kaydetme, sadece yazdır.
- `--no-history`: Spotify dinleme geçmişini zevk profiline katma.

İlk `make` komutunda tarayıcı açılır ve Spotify izni istenir (bir kere). İlk liste ~250 parçayı analiz ettiği için
birkaç dakika sürer. Analizler `data/` klasöründe önbelleğe alındığı için sonraki listeler çok daha hızlı çıkar.

Dinledikten sonra:
```bash
python radio.py rate     # [b] beğendim  [s] sevmedim  [Enter] geç
```
Sevmediklerin bir daha gelmez, onlara benzeyenler de aşağı iner.

## 4. GitHub'a gönderme

Depo hazır ve ilk commit yapılmış. GitHub'da **boş** bir depo aç (README ekleme): [github.com/new](https://github.com/new), ör. adı `vibe-radio`, Private.

```bash
cd vibe-radio
git remote add origin https://github.com/KULLANICI_ADIN/vibe-radio.git
git push -u origin main
```
Ya da GitHub CLI ile tek satır: `gh repo create vibe-radio --private --source . --push`

Her push'ta GitHub Actions testleri çalıştırır (`.github/workflows/tests.yml`).

İlk push'tan önce anahtarlarının gitmediğinden emin ol: `git status` çıktısında `.env` **görünmemeli**.

## Nasıl çalışır

1. **Adaylar** (`vibe_radio/recommend.py → gather`): her tohum için Deezer sanatçı radyosu, benzer sanatçıların
   en popüler parçaları ve (anahtar varsa) Last.fm `track.getSimilar`. Bu kaynakların ortak puanı "ortak dinleme" skorunu oluşturur.
2. **Vibe** (`embed.py`): önizlemeler `laion/larger_clap_music` modeliyle vektöre çevrilir. Tohum vektörlerinin
   ortalaması hedeftir. `--vibe` verdiysen metin vektörü de %30 karışır.
3. **Zevk**: 👍 verdiklerin (ağırlık 1.0) ve Spotify'daki en çok dinlediklerin/kaydettiklerin (0.5) bir merkez,
   👎 verdiklerin başka bir merkez oluşturur. Aday birinciye yakın, ikinciden uzaksa puanı artar.
4. **Seçim**: aynı sanatçıdan en fazla 2 parça seçilir. Aynı şarkının remaster/live sürümleri ve sesi neredeyse aynı olan kopyalar elenir.

## Sınırlar
- Deezer'de önizlemesi olmayan parçalar analiz edilemez ve listeye girmez.
- Spotify araması sonuç sınırı 10. Eşleşme bulunamayan parçalar listeye eklenmez; kaç tanesinin bulunamadığı ekrana yazılır.
- Testler: `pip install -r requirements-dev.txt && pytest`
