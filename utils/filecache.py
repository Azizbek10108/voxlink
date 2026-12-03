"""
Yuborilgan audio/video fayllar keshi.

Bir xil link + format/sifat qayta so'ralsa, bot qayta yuklab olmaydi va qayta yuklamaydi —
Telegram'dagi tayyor faylni file_id orqali darhol yuboradi. Server yuki, trafik va kutish
vaqti keskin kamayadi (mashhur qo'shiq/videolarda ayniqsa).

Eslatma: file_id aynan SHU bot tokeniga bog'liq. Token almashtirilsa, eski file_id lar
ishlamaydi — bot buni o'zi aniqlab, keshni o'chiradi va qaytadan yuklaydi.
"""
import hashlib
import logging
import re
from urllib.parse import urlparse, parse_qs

from sqlalchemy import delete

from database import async_session, SentFile

logger = logging.getLogger(__name__)

_TRACKING = {"igsh", "igshid", "si", "fbclid", "feature", "utm_source", "utm_medium",
             "utm_campaign", "utm_term", "utm_content", "pp", "ref", "share_id"}


def normalize_url(url: str) -> str:
    """Bir videoning turli ko'rinishdagi linklarini bitta kalitga keltiradi."""
    u = urlparse((url or "").strip())
    host = (u.netloc or "").lower().removeprefix("www.").removeprefix("m.")
    path = u.path.rstrip("/")
    if host in ("youtube.com", "music.youtube.com"):
        v = parse_qs(u.query).get("v", [""])[0]
        if v:
            return f"yt:{v}"
        m = re.match(r"^/(shorts|embed|live)/([\w-]{6,})", path)
        if m:
            return f"yt:{m.group(2)}"
    if host == "youtu.be" and path:
        return f"yt:{path.lstrip('/').split('/')[0]}"
    q = {k: v for k, v in parse_qs(u.query).items() if k.lower() not in _TRACKING}
    qs = "&".join(f"{k}={v[0]}" for k, v in sorted(q.items()))
    return f"{host}{path}" + (f"?{qs}" if qs else "")


def cache_key(kind: str, variant: str, url: str) -> str:
    """kind: 'a' (audio) / 'v' (video); variant: format yoki sifat (mp3, 720p ...)"""
    h = hashlib.sha1(normalize_url(url).encode()).hexdigest()[:40]
    return f"{kind}:{variant}:{h}"[:80]


async def get_cached(key: str):
    """(file_id, title) yoki None. Topilsa hits ni oshiradi."""
    try:
        async with async_session() as session:
            row = await session.get(SentFile, key)
            if not row:
                return None
            row.hits = (row.hits or 0) + 1
            await session.commit()
            return row.file_id, row.title or ""
    except Exception as e:
        logger.warning("filecache get xatosi: %s", e)
        return None


async def put_cached(key: str, file_id: str, title: str = "") -> None:
    if not file_id:
        return
    try:
        async with async_session() as session:
            row = await session.get(SentFile, key)
            if row:
                row.file_id, row.title = file_id, (title or "")[:300]
            else:
                session.add(SentFile(key=key, file_id=file_id, title=(title or "")[:300]))
            await session.commit()
    except Exception as e:
        logger.warning("filecache put xatosi: %s", e)


async def drop_cached(key: str) -> None:
    try:
        async with async_session() as session:
            await session.execute(delete(SentFile).where(SentFile.key == key))
            await session.commit()
    except Exception as e:
        logger.warning("filecache drop xatosi: %s", e)
