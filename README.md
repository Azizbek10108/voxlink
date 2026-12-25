# VoxLink Lite — musiqa topuvchi bot

- Havola (YouTube, Instagram, X, TikTok va boshqa yt-dlp saytlari) → qo'shiqni aniqlaydi (60 soniyalik parcha)
- Ovozli xabar / audio / qisqa video (20 MB gacha) → aniqlaydi (Shazam → ACRCloud → AudD)
- Qo'shiq nomi → natijalar → audio yuklab beradi
- Tillar: uz / ru / en
- Admin (`/admin` + parol): statistika, xabar tarqatish, kutish stikeri / GIF

## Ishga tushirish
1. Python 3.11+, ffmpeg va Deno (YouTube uchun) o'rnating.
2. `cp .env.example .env` va `BOT_TOKEN`, `ADMIN_IDS`, `ADMIN_PASSWORD` ni to'ldiring.
3. `pip install -r requirements.txt`, so'ng `python main.py`.

## Cookies (ixtiyoriy)
Sayt "Sign in" yoki "login required" desa, brauzerdan Netscape formatidagi `cookies.txt` ni eksport qilib,
loyiha papkasiga qo'ying. Alohida (asosiy bo'lmagan) akkaunt ishlating va faylni hech kimga bermang.
