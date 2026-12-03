# VoxLink Lite

Kichik (bepul) serverlar uchun yengillashtirilgan musiqa boti.

## Nima qila oladi

**Foydalanuvchi uchun**
- 🔗 Havola (YouTube, TikTok, Instagram...) yuboradi → audio **MP3** (50 MB gacha, ~40 daqiqagacha) yoki 🎬 **yengil video** (480p gacha, 49 MB gacha, 10 daqiqagacha, qayta kodlashsiz) oladi
- 🔍 Qo'shiq nomini yozadi → 5 ta natija → tanlaydi → MP3 oladi
- 🎤 Ovozli xabar / audio / qisqa video (20 MB gacha) yuboradi → qo'shiq nomi va ijrochisi aniqlanadi (Shazam → ACRCloud → AudD)
- 📝 Qo'shiq matni (nom bo'yicha yoki matndan parcha bo'yicha)
- 🌐 6 til: uz / ru / en / es / tr / de
- Bir marta yuborilgan MP3 qayta yuklanmaydi (Telegram `file_id` keshi) — trafik tejaladi

**Admin uchun** (`/admin` + parol)
- 📊 **Statistika:** jami foydalanuvchilar, **faol foydalanuvchilar** (24 soat / 7 kun / 30 kun), yangi foydalanuvchilar, tillar
- 🔄 **Kutubxonalarni yangilash:** yt-dlp (yuklash) va shazamio (musiqa aniqlash) — bot ichidan, qayta ishga tushirmasdan.
  Yangilangach sinov o'tkaziladi; sinovdan o'tmasa avvalgi versiyaga **avtomatik qaytariladi**.
  Tezkor buyruq: `/update`

**Olib tashlanganlar** (resurs tejash uchun): HD video, audio tahrirlash, pleylistlar, o'yin, Premium, grafik/Excel,
broadcast, bloklash, userbot (50 MB dan katta fayllar), avto-zaxira.

## Tezkor ishga tushirish (o'z kompyuteringizda, Windows/Linux)
1. Python 3.11+ va ffmpeg o'rnating. Windows: `winget install Gyan.FFmpeg`, so'ng terminalni **yopib qayta oching**;
   tekshirish: `ffmpeg -version` va `ffprobe -version`. Muqobil: `ffmpeg.exe` va `ffprobe.exe` ni loyihadagi `bin` papkaga tashlang (bot o'zi topadi).
2. `Copy-Item .env.example .env` (Windows) / `cp .env.example .env` va `.env` ni to'ldiring: `BOT_TOKEN`, `ADMIN_IDS`, `ADMIN_PASSWORD`.
   `DATABASE_URL` ni **bo'sh qoldiring** — bot SQLite (`voxlink.db`) bilan o'zi ishlaydi.
3. `pip install -r requirements.txt` → `python main.py`.

> `ADMIN_IDS` va boshqa qiymatlar faqat `.env` da. `config.py` ni o'zgartirish shart emas.

## Resurs

| | |
|---|---|
| Bot bo'sh turganda | ~190 MB RAM (o'lchangan) |
| Bitta yuklash/aniqlash paytida | +100–200 MB (yt-dlp, ffmpeg, Shazam alohida jarayonlar; taxminiy) |
| Tavsiya | **512 MB RAM**, `MAX_CONCURRENT_JOBS=1` |
| 256 MB | yetmaydi |
| Disk | imidj ~1–1.5 GB; vaqtinchalik fayllar har so'rovdan keyin o'chiriladi |

## O'rnatish (Render + Neon, kartasiz)

> Render bepul tarifida karta talab qilinishi mumkin — manbalar turlicha yozadi. Ro'yxatdan o'tishda o'zingiz ko'rasiz.

### 1) Baza — Neon
1. https://neon.tech da ro'yxatdan o'ting → yangi loyiha yarating.
2. **Connection string** ni nusxalang (`postgresql://...neon.tech/...?sslmode=require`).
   Uni **o'zgartirmasdan** `DATABASE_URL` ga qo'yasiz — bot o'zi kerakli formatga o'giradi.

### 2) Bot — Render
1. Loyihani GitHub'ga yuklang (`.env`, `cookies.txt` yuklanmaydi — `.gitignore` himoya qiladi).
2. Render → **New → Web Service** → repo'ni tanlang → **Runtime: Docker** → **Free**.
3. **Environment** bo'limiga qo'shing:

| O'zgaruvchi | Qiymat |
|---|---|
| `BOT_TOKEN` | @BotFather bergan token |
| `ADMIN_IDS` | Telegram ID'ingiz (botda `/myid` yozing) |
| `ADMIN_PASSWORD` | uzun, noyob parol |
| `DATABASE_URL` | Neon connection string |
| `MAX_CONCURRENT_JOBS` | `1` |

   `PORT` ni Render o'zi beradi. Qolgan sozlamalar `.env.example` da.

### 3) Botni uxlatmaslik (muhim)
Render bepul veb-servisi ~15 daqiqa so'rov bo'lmasa uxlaydi. Bot esa Telegram'dan o'zi so'rab turadi (polling), shuning uchun
uxlasa, javob bermay qoladi. Yechim: **UptimeRobot** (bepul) da har 5 daqiqada
`https://<sizning-servis>.onrender.com/health` manzilini tekshiradigan monitor qo'shing.
Bepul soat limiti (oyiga ~750 soat) bitta doimiy servisga yetadi.

### 4) Tekshirish
1. Botga `/start` yozing.
2. `/admin` → parol → **📊 Statistika** va **🔄 Kutubxonalarni yangilash** ko'rinishi kerak.

## Muhim eslatmalar

- **Yangilashlar vaqtinchalik.** Bepul hostinglarda disk saqlanmaydi: servis qayta deploy qilinsa yoki qayta ishga tushsa,
  kutubxonalar imidjdagi versiyaga qaytadi. Shunda admin paneldan yana yangilang (yoki `UPDATE_ON_START=1` qo'ying).
- **YouTube bloklashi mumkin.** Datacenter IP'lardan YouTube ba'zan "Sign in to confirm you're not a bot" deydi. Yechimlar:
  `YTDLP_PROXY` (uy/mobil proksi) yoki `cookies.txt` (Render → *Secret Files* orqali `/app/cookies.txt`).
  Bu holatda yuklash vaqti-vaqti bilan ishlamasligi mumkin; musiqa aniqlash (Shazam) bunga bog'liq emas.
- **Majburiy kanal:** `REQUIRED_CHANNEL=@kanal` qo'ysangiz, foydalanuvchi a'zo bo'lishi shart (bot kanalda admin bo'lishi kerak).
- **Maxfiy ma'lumotlar** faqat muhit o'zgaruvchilarida. Kodda token/parol yo'q.
- Kompyuter yoki VPS'da: `docker build -t voxlink-lite . && docker run --env-file .env -p 8080:8080 -e PORT=8080 voxlink-lite`

## Fayllar

```
main.py                 # ishga tushirish, veb-port (/health), polling
config.py               # faqat muhit o'zgaruvchilari
database.py             # users, search_logs, sent_files (PostgreSQL)
handlers/user.py        # havola, qidiruv, aniqlash, matn, til
handlers/admin.py       # /admin: statistika + kutubxonalarni yangilash
keyboards/buttons.py
locales/texts.py        # 6 til
middlewares/throttling.py
utils/downloader.py     # yt-dlp, Shazam/ACRCloud/AudD, yangilash
utils/recognizer.py     # ACRCloud
utils/lyrics.py  utils/filecache.py  utils/memstore.py  utils/shazam_worker.py
Dockerfile  requirements.txt  render.yaml  .env.example
```
