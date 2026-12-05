"""
Qo'shiq matni. Bir nechta bepul xizmatdan ketma-ket urinadi (biri ishlamasa — keyingisi):
  1) LRCLIB  (lrclib.net)        — katalogi katta, kalit kerak emas
  2) lyrics.ovh (api.lyrics.ovh) — zaxira (katalogi kichikroq)
Eslatma: bepul matn xizmatlari ba'zan to'xtab qoladi (masalan chartlyrics yopilgan), shuning uchun bitta xizmatga tayanmaymiz.
"""
import logging
import os
import re
import time
from urllib.parse import quote

import aiohttp

logger = logging.getLogger(__name__)

LRCLIB_URL = os.environ.get("LRCLIB_URL", "https://lrclib.net").rstrip("/")
OVH_URL = os.environ.get("LYRICS_OVH_URL", "https://api.lyrics.ovh").rstrip("/")
_HEADERS = {"User-Agent": "VoxLinkBot/1.0 (Telegram music bot)"}
_TIMEOUT = aiohttp.ClientTimeout(total=10)
MAX_LEN = 3000

_SYNC_TAG = re.compile(r"\[\d{1,3}:\d{2}(?:[.:]\d{1,3})?\]\s*")


def _clean(text: str) -> str:
    """Vaqt belgilarini ([00:12.30]) olib tashlaydi va uzun matnni qisqartiradi."""
    text = _SYNC_TAG.sub("", text or "").strip()
    if len(text) > MAX_LEN:
        text = text[:MAX_LEN].rstrip() + "\n\n..."
    return text


def _pick_lrclib(items) -> dict:
    """LRCLIB natijalaridan matni bor birinchisini tanlaydi (instrumental va bo'sh yozuvlarni o'tkazib yuboradi)."""
    for it in items or []:
        if not isinstance(it, dict) or it.get("instrumental"):
            continue
        text = _clean(it.get("plainLyrics") or it.get("syncedLyrics") or "")
        if text:
            return {
                "found": True,
                "title": it.get("trackName") or it.get("name") or "",
                "artist": it.get("artistName") or "",
                "lyrics": text,
                "source": "lrclib",
            }
    return {}


async def _get_json(session: aiohttp.ClientSession, url: str, params: dict = None):
    """JSON qaytaradi; 404 -> None; boshqa xatolarda istisno ko'taradi (chaqiruvchi log yozadi)."""
    async with session.get(url, params=params, timeout=_TIMEOUT, headers=_HEADERS) as resp:
        if resp.status == 404:
            return None
        resp.raise_for_status()
        return await resp.json(content_type=None)


# ---------------- LRCLIB ----------------
async def _lrclib_get(session, artist: str, title: str) -> dict:
    data = await _get_json(session, f"{LRCLIB_URL}/api/get", {"artist_name": artist, "track_name": title})
    return _pick_lrclib([data]) if isinstance(data, dict) else {}


async def _lrclib_search(session, q: str = "", artist: str = "", title: str = "") -> dict:
    params = {"q": q} if q else {"artist_name": artist, "track_name": title}
    data = await _get_json(session, f"{LRCLIB_URL}/api/search", params)
    return _pick_lrclib(data if isinstance(data, list) else [])


# ---------------- lyrics.ovh ----------------
async def _ovh_lyrics(session, artist: str, title: str) -> dict:
    # artist/title ichida "/" yoki "?" bo'lishi mumkin — yo'lga qo'yishdan oldin to'liq kodlaymiz
    data = await _get_json(session, f"{OVH_URL}/v1/{quote(artist, safe='')}/{quote(title, safe='')}")
    text = _clean((data or {}).get("lyrics", "")) if isinstance(data, dict) else ""
    if text:
        return {"found": True, "title": title, "artist": artist, "lyrics": text, "source": "lyrics.ovh"}
    return {}


async def _ovh_suggest(session, q: str) -> list:
    data = await _get_json(session, f"{OVH_URL}/suggest/{quote(q, safe='')}")
    return (data or {}).get("data", []) if isinstance(data, dict) else []


async def _safe(name: str, coro):
    """Bitta xizmatdagi xato qolganlariga xalaqit bermasin."""
    try:
        return await coro
    except Exception as e:  # noqa: BLE001
        logger.warning("[lyrics:%s] xato: %s: %s", name, type(e).__name__, str(e)[:120])
        return {}


async def get_lyrics(query: str, artist: str = "", title: str = "") -> dict:
    """
    Qo'shiq matni. artist va title ma'lum bo'lsa (masalan aniqlangan qo'shiq) — aniq qidiradi;
    aks holda `query` erkin matn sifatida qidiriladi.
    Qaytaradi: {"found": True, "title", "artist", "lyrics", "source"} yoki {"found": False}.
    """
    try:
        async with aiohttp.ClientSession() as session:
            if artist and title:
                for name, make in (
                    ("lrclib:get", lambda: _lrclib_get(session, artist, title)),
                    ("lrclib:search", lambda: _lrclib_search(session, artist=artist, title=title)),
                    ("ovh:lyrics", lambda: _ovh_lyrics(session, artist, title)),
                ):
                    res = await _safe(name, make())      # keyingi so'rov faqat oldingisi topmaganda yaratiladi
                    if res.get("found"):
                        return res

            q = (query or f"{artist} {title}").strip()
            if q:
                res = await _safe("lrclib:search", _lrclib_search(session, q=q))
                if res.get("found"):
                    return res
                # lyrics.ovh: avval qo'shiqni topadi (suggest), keyin matnini oladi
                tracks = await _safe("ovh:suggest", _ovh_suggest(session, q)) or []
                for track in (tracks if isinstance(tracks, list) else [])[:3]:
                    a = (track.get("artist") or {}).get("name", "")
                    t = track.get("title", "")
                    if not (a and t):
                        continue
                    res = await _safe("ovh:lyrics", _ovh_lyrics(session, a, t))
                    if res.get("found"):
                        return res
                    res = await _safe("lrclib:get", _lrclib_get(session, a, t))
                    if res.get("found"):
                        return res
    except Exception as e:  # noqa: BLE001
        logger.warning("get_lyrics kutilmagan xato: %s", e)
        return {"found": False, "error": str(e)}
    return {"found": False}


async def find_song_by_lyrics(lyrics_fragment: str) -> dict:
    """Qo'shiq matnidan parcha bo'yicha qo'shiqni topadi (taxminiy)."""
    fragment = (lyrics_fragment or "").strip()
    if not fragment:
        return {"found": False}
    words = fragment.lower().split()
    try:
        async with aiohttp.ClientSession() as session:
            candidates = []
            tracks = await _safe("ovh:suggest", _ovh_suggest(session, fragment)) or []
            for track in (tracks if isinstance(tracks, list) else [])[:5]:
                a = (track.get("artist") or {}).get("name", "")
                t = track.get("title", "")
                if a and t:
                    candidates.append((a, t))
            lr = await _safe("lrclib:search", _lrclib_search(session, q=fragment))
            if lr.get("found") and (lr["artist"], lr["title"]) not in candidates:
                candidates.append((lr["artist"], lr["title"]))

            first = None
            for a, t in candidates:
                res = await _safe("lrclib:get", _lrclib_get(session, a, t))
                if not res.get("found"):
                    res = await _safe("ovh:lyrics", _ovh_lyrics(session, a, t))
                text = res.get("lyrics", "") if res.get("found") else ""
                if first is None:
                    first = {"found": True, "title": t, "artist": a, "full_title": f"{a} - {t}", "lyrics": text}
                if text and words:
                    low = text.lower()
                    if sum(1 for w in words if w in low) >= len(words) * 0.5:
                        return {"found": True, "title": t, "artist": a, "full_title": f"{a} - {t}", "lyrics": text}
            if first:
                return first
    except Exception as e:  # noqa: BLE001
        logger.warning("find_song_by_lyrics xato: %s", e)
    return {"found": False}


async def check_providers() -> list:
    """Diagnostika uchun: [(nom, ok, soniya, izoh)] — har bir matn xizmatiga bitta yengil so'rov."""
    out = []
    checks = (
        ("LRCLIB", f"{LRCLIB_URL}/api/get", {"artist_name": "Ed Sheeran", "track_name": "Shape of You"}),
        ("lyrics.ovh", f"{OVH_URL}/v1/Ed%20Sheeran/Shape%20of%20You", None),
    )
    async with aiohttp.ClientSession() as session:
        for name, url, params in checks:
            t0 = time.monotonic()
            try:
                async with session.get(url, params=params, timeout=_TIMEOUT, headers=_HEADERS) as resp:
                    ok = resp.status == 200
                    note = f"HTTP {resp.status}"
            except Exception as e:  # noqa: BLE001
                ok, note = False, f"{type(e).__name__}"
            out.append((name, ok, time.monotonic() - t0, note))
    return out
