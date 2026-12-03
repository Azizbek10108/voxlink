# ===================================================
# VOXLINK LITE - SOZLAMALAR
# ===================================================
# Hamma maxfiy qiymatlar FAQAT muhit o'zgaruvchilaridan (.env yoki hosting panelidagi
# "Environment" bo'limidan) o'qiladi. Kod ichiga token/parol yozilmaydi.
import os
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

from dotenv import load_dotenv

load_dotenv()


def _int_list(name: str) -> list:
    return [int(x.strip()) for x in os.getenv(name, "").split(",") if x.strip().lstrip("-").isdigit()]


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


# ===== BOT =====
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_IDS = _int_list("ADMIN_IDS")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
ADMIN_CONTACT = os.getenv("ADMIN_CONTACT", "")

# Kanal (ixtiyoriy). REQUIRED_CHANNEL berilsa — foydalanuvchi shu kanalga a'zo bo'lishi shart
# (bot o'sha kanalda ADMIN bo'lishi kerak). Masalan: REQUIRED_CHANNEL=@mening_kanalim
CHANNEL_NAME = os.getenv("CHANNEL_NAME", "")
CHANNEL_LINK = os.getenv("CHANNEL_LINK", "")
REQUIRED_CHANNEL = os.getenv("REQUIRED_CHANNEL", "").strip()

# ===== LIMITLAR =====
HOURLY_LIMIT = _int("HOURLY_LIMIT", 30)          # bitta foydalanuvchi uchun soatiga so'rovlar soni
MAX_AUDIO_MINUTES = _int("MAX_AUDIO_MINUTES", 40)  # shundan uzun audio yuklanmaydi (Telegram 50 MB chegarasi)
TG_FILE_LIMIT_MB = 49                              # Telegram bot orqali yuborish chegarasi (50 MB) dan xavfsiz past
MAX_VIDEO_MINUTES = _int("MAX_VIDEO_MINUTES", 10)

# ===== MUSIQA ANIQLASH (ixtiyoriy zaxira xizmatlari) =====
ACRCLOUD_KEY = os.getenv("ACRCLOUD_KEY", "")
ACRCLOUD_SECRET = os.getenv("ACRCLOUD_SECRET", "")
ACRCLOUD_HOST = os.getenv("ACRCLOUD_HOST", "identify-eu-west-1.acrcloud.com")
AUDD_TOKEN = os.getenv("AUDD_TOKEN", "")

# ===== VEB-PORT (Render/Back4app kabi hostinglar uchun) =====
PORT = _int("PORT", 0)


# ===== MA'LUMOTLAR BAZASI =====
def build_database_url() -> str:
    """
    Baza manzili. Tartib:
      1) DATABASE_URL berilgan bo'lsa (masalan Neon: postgresql://user:pass@host/db?sslmode=require) — PostgreSQL.
         asyncpg `sslmode` / `channel_binding` ni tanimaydi, shuning uchun ular `ssl=require` ga almashtiriladi.
      2) DB_HOST berilgan bo'lsa — DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASS dan PostgreSQL.
      3) Hech narsa berilmasa — SQLite fayl (voxlink.db). O'z kompyuteringizda ishlatish uchun eng oddiy yo'l:
         hech narsa o'rnatish va sozlash shart emas. (Hostingda disk saqlanmaydi — u yerda Neon ishlating.)
    """
    raw = os.getenv("DATABASE_URL", "").strip()
    if raw.startswith("sqlite"):
        return raw.replace("sqlite://", "sqlite+aiosqlite://", 1) if "+aiosqlite" not in raw else raw
    if not raw:
        host = os.getenv("DB_HOST", "").strip()
        if not host:
            return "sqlite+aiosqlite:///voxlink.db"
        port = os.getenv("DB_PORT", "5432")
        name = os.getenv("DB_NAME", "voxlink")
        user = os.getenv("DB_USER", "postgres")
        pwd = os.getenv("DB_PASS", "")
        return f"postgresql+asyncpg://{user}:{pwd}@{host}:{port}/{name}"

    parts = urlsplit(raw)
    query = dict(parse_qsl(parts.query))
    need_ssl = query.get("sslmode", "").lower() in ("require", "verify-ca", "verify-full") \
        or query.get("ssl", "").lower() in ("require", "true", "1") \
        or "neon.tech" in (parts.hostname or "")
    new_query = {"ssl": "require"} if need_ssl else {}
    return urlunsplit(("postgresql+asyncpg", parts.netloc, parts.path, urlencode(new_query), ""))


DATABASE_URL = build_database_url()
IS_SQLITE = DATABASE_URL.startswith("sqlite")