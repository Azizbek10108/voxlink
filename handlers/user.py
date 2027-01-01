import asyncio
import html
import logging
import os
import re
import shutil
import tempfile
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

from aiogram import Router, F
from aiogram.enums import ChatAction
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, FSInputFile
from sqlalchemy import select, func, and_

from config import (
    ADMIN_IDS, HOURLY_LIMIT, MAX_AUDIO_MINUTES, TG_FILE_LIMIT_MB, REQUIRED_CHANNEL, CHANNEL_NAME,
)
from database import async_session, User, SearchLog
from keyboards.buttons import (
    user_main_menu, language_kb, search_results_kb, recognized_actions_kb, subscribe_kb,
    BTN_FIND_TEXTS, BTN_LANGUAGE_TEXTS,
)
from locales.texts import t
from utils.downloader import (
    is_url, extract_url, is_valid_url, is_public_url, search_media, download_audio, download_audio_snippet,
    recognize_music, pick_best_result,
)
from utils import mem
from utils.downloader import queue_waiting, queue_running
from utils.filecache import cache_key, get_cached, put_cached, drop_cached
from utils.memstore import TTLStore
from utils.wait import Wait

router = Router()
logger = logging.getLogger(__name__)

# Audio formati: mp3 (standart) yoki m4a. m4a qayta kodlashsiz olinadi — sekin serverda ancha tezroq.
AUDIO_FORMAT = os.environ.get("AUDIO_FORMAT", "mp3").strip().lower()
if AUDIO_FORMAT not in ("mp3", "m4a"):
    AUDIO_FORMAT = "mp3"

# Foydalanuvchi so'rovlari vaqtinchalik xotirada (30 daqiqa) saqlanadi.
# Kalitlar: "<uid>:link" (url), "<uid>:info", "<uid>:results", "<uid>:rec" (aniqlangan qo'shiq)
store = TTLStore(ttl=1800, max_items=5000)

# Bir foydalanuvchi bir vaqtda faqat bitta og'ir ish (yuklash/aniqlash) qila oladi
_busy: set = set()


# ==================== YORDAMCHI FUNKSIYALAR ====================

@asynccontextmanager
async def timed(label: str, uid: int = 0):
    """Qadam qancha vaqt olganini logga yozadi: '⏱ [uid] yuklash: 12.3 s'. Sekin joyni topish uchun."""
    t0 = time.monotonic()
    try:
        yield
    finally:
        logger.info("⏱ [%s] %s: %.1f s", uid, label, time.monotonic() - t0)


# Foydalanuvchi tili xotirada 10 daqiqa saqlanadi — har xabarda bazaga (Neon) borib kutmaslik uchun.
lang_cache = TTLStore(ttl=600, max_items=20000)
_bg_tasks: set = set()


async def get_lang(tg_user) -> str:
    """Foydalanuvchi tilini qaytaradi; bazada bo'lmasa — yaratadi; ismi o'zgargan bo'lsa — yangilaydi."""
    cached = lang_cache.get(tg_user.id)
    if cached:
        return cached
    async with timed("baza: foydalanuvchi", tg_user.id):
        async with async_session() as session:
            user = await session.get(User, tg_user.id)
            if not user:
                lang = tg_user.language_code if tg_user.language_code in ("uz", "ru", "en") else "uz"
                user = User(id=tg_user.id, username=tg_user.username, full_name=tg_user.full_name or "-", lang=lang)
                session.add(user)
                await session.commit()
            elif user.username != tg_user.username or user.full_name != (tg_user.full_name or "-"):
                user.username, user.full_name = tg_user.username, tg_user.full_name or "-"
                await session.commit()
            lang_cache[tg_user.id] = user.lang or "uz"
            return user.lang or "uz"


async def _log_action(uid: int, query: str, media_type: str):
    try:
        async with async_session() as session:
            session.add(SearchLog(user_id=uid, query=(query or "")[:300], media_type=media_type))
            await session.commit()
    except Exception as e:
        logger.warning("log_action xatosi: %s", e)


async def log_action(uid: int, query: str, media_type: str):
    """Harakatni logga yozadi FON rejimida — foydalanuvchi javobni bazani kutmasdan oladi."""
    task = asyncio.create_task(_log_action(uid, query, media_type))
    _bg_tasks.add(task)
    task.add_done_callback(_bg_tasks.discard)


async def is_subscribed(bot, uid: int) -> bool:
    if not REQUIRED_CHANNEL:
        return True
    try:
        member = await bot.get_chat_member(REQUIRED_CHANNEL, uid)
        return member.status not in ("left", "kicked", "banned")
    except Exception:
        return True  # tekshirib bo'lmasa — foydalanuvchini to'sib qo'ymaymiz


async def gate(message: Message, tg_user=None):
    """Til qaytaradi. Kanalga obuna talab qilinsa va a'zo bo'lmasa — xabar yuborib None qaytaradi."""
    tg_user = tg_user or message.from_user
    lang = await get_lang(tg_user)
    if not await is_subscribed(message.bot, tg_user.id):
        await message.answer(
            t(lang, "sub_required", channel_name=CHANNEL_NAME or REQUIRED_CHANNEL),
            parse_mode="HTML", reply_markup=subscribe_kb(lang, REQUIRED_CHANNEL),
        )
        return None
    return lang


async def over_limit(uid: int) -> bool:
    if uid in ADMIN_IDS:
        return False
    hour_ago = datetime.utcnow() - timedelta(hours=1)
    async with async_session() as session:
        n = await session.scalar(
            select(func.count(SearchLog.id)).where(and_(SearchLog.user_id == uid, SearchLog.created_at >= hour_ago))
        ) or 0
    return n >= HOURLY_LIMIT


async def _begin_job(message, uid: int, lang: str) -> bool:
    """Og'ir ishdan oldin tekshiruv. _busy darhol band qilinadi — ikki marta bosishdan himoya."""
    if uid in _busy:
        await message.answer(t(lang, "busy"))
        return False
    _busy.add(uid)
    allowed = False
    try:
        if await _admit(message, lang):
            if await over_limit(uid):
                await message.answer(t(lang, "rate_limit", limit=HOURLY_LIMIT))
            else:
                allowed = True
    finally:
        if not allowed:
            _busy.discard(uid)
    return allowed


def _is_ffmpeg_error(text: str) -> bool:
    low = (text or "").lower()
    return "ffmpeg" in low or "ffprobe" in low


def _clean_title(name: str) -> str:
    return (name or "Audio").replace("_", " ").strip()[:120]


def _rm_tmp(path: str):
    """Yuklangan fayl va uning vaqtinchalik papkasini o'chiradi."""
    try:
        shutil.rmtree(os.path.dirname(path), ignore_errors=True)
    except Exception:
        pass


MAX_QUEUE = int(os.environ.get("MAX_QUEUE", "8"))                 # shundan ko'p so'rov navbatda bo'lsa — yangisi rad etiladi
MEM_GUARD = float(os.environ.get("MEM_GUARD", "0.90"))            # xotira shu ulushdan oshsa (va ish ketayotgan bo'lsa) — yangisi rad etiladi


async def _admit(message, lang: str) -> bool:
    """Ko'p odam kirganda bot qulamasligi uchun: navbat juda uzun yoki xotira to'lay deb tursa — yangi og'ir so'rov
    jimgina osilib qolmaydi, balki muloyim xabar bilan rad etiladi (hech narsa buzilmaydi, foydalanuvchi keyinroq urinadi)."""
    ratio = mem.memory_ratio()
    if queue_waiting() >= MAX_QUEUE or (ratio is not None and ratio >= MEM_GUARD and queue_running() >= 1):
        await message.answer(t(lang, "queue_full"))
        return False
    return True


# ==================== TIKLASH: tugma ma'lumotlari xabarning o'zidan ====================
# Ma'lumotlar xotirada (store) saqlanadi — server qayta ishga tushsa yoki 30 daqiqa o'tsa yo'qoladi.
# Shuning uchun tugma bosilganda ma'lumot avval XABARNING O'ZIDAN tiklanadi (havola, aniqlangan qo'shiq, video ID).


def _rec_from_message(message) -> dict:
    """Aniqlangan qo'shiq xabaridan ('🎵 nomi' va '👤 ijrochi' qatorlari) nom va ijrochini tiklaydi."""
    text = getattr(message, "caption", None) or getattr(message, "text", None) or ""
    title = artist = ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("🎵") and not title:
            title = line[1:].strip()
        elif line.startswith("👤") and not artist:
            artist = line[1:].strip()
    return {"title": title, "artist": artist} if title and artist else {}


_YT_ID = re.compile(r"^[\w-]{11}$")


async def _resolve_pick_from_markup(callback) -> dict:
    """Eski (indeksli) tugma va xotira bo'sh bo'lsa: tugma matnidan ('1. Nomi (3:45)') qo'shiq nomini olib, qayta qidiradi."""
    try:
        for row in callback.message.reply_markup.inline_keyboard:
            for b in row:
                if b.callback_data == callback.data:
                    q = re.sub(r"^\d+\.\s*", "", b.text)
                    q = re.sub(r"\s*\(\d+:\d{2}\)$", "", q).rstrip(".").strip()
                    if q:
                        res = await search_media(q, limit=1)
                        return res[0] if res else {}
    except Exception as e:  # noqa: BLE001
        logger.warning("tugmadan tiklash xatosi: %s", e)
    return {}


# ==================== MUSIQA ANIQLASH ====================

async def show_recognized(message: Message, uid: int, lang: str, result: dict):
    title, artist, cover = result.get("title", ""), result.get("artist", ""), result.get("cover", "")
    store[f"{uid}:rec"] = {"title": title, "artist": artist}
    text = t(lang, "recognized", title=html.escape(title), artist=html.escape(artist))
    if result.get("uncertain"):
        note = {"uz": "⚠️ Aniq emas, tekshirib ko'ring.", "ru": "⚠️ Не уверен, проверьте.",
                "en": "⚠️ Not certain, please check."}
        text += "\n\n" + note.get(lang, note["uz"])
        for alt in result.get("alternatives", []):
            text += "\n• " + html.escape(alt)[:150]
    kb = recognized_actions_kb(lang)
    if cover:
        try:
            await message.answer_photo(photo=cover, caption=text, parse_mode="HTML", reply_markup=kb)
            return
        except Exception:
            pass
    await message.answer(text, parse_mode="HTML", reply_markup=kb)


async def _reply_not_recognized(message: Message, lang: str, result: dict):
    if result and result.get("reason") == "service_down":
        await message.answer(t(lang, "service_down"))
    else:
        await message.answer(t(lang, "err_music_not_found"))


# ==================== START / TIL / MENYU ====================

@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    lang = await gate(message)
    if not lang:
        return
    await message.answer(t(lang, "welcome"), reply_markup=user_main_menu(lang))


@router.message(F.text.in_(BTN_LANGUAGE_TEXTS))
async def choose_language(message: Message, state: FSMContext):
    await state.clear()
    lang = await get_lang(message.from_user)
    await message.answer(t(lang, "choose_language"), reply_markup=language_kb())


@router.callback_query(F.data.startswith("lang_"))
async def set_language(callback: CallbackQuery):
    lang = callback.data.replace("lang_", "")
    async with async_session() as session:
        user = await session.get(User, callback.from_user.id)
        if user:
            user.lang = lang
            await session.commit()
    lang_cache[callback.from_user.id] = lang
    try:
        await callback.message.edit_reply_markup()
    except Exception:
        pass
    await callback.message.answer(t(lang, "language_set"), reply_markup=user_main_menu(lang))
    await callback.answer()


@router.callback_query(F.data == "check_subscription")
async def check_sub_callback(callback: CallbackQuery):
    lang = await get_lang(callback.from_user)
    if await is_subscribed(callback.bot, callback.from_user.id):
        try:
            await callback.message.edit_reply_markup()
        except Exception:
            pass
        await callback.message.answer(t(lang, "sub_thanks"), reply_markup=user_main_menu(lang))
        await callback.answer()
    else:
        await callback.answer(t(lang, "sub_not_yet"), show_alert=True)


# ==================== AUDIO / OVOZ / VIDEO -> MUSIQA ANIQLASH ====================

@router.message(F.audio | F.voice | F.video | F.video_note)
async def media_recognize(message: Message, state: FSMContext):
    lang = await gate(message)
    if not lang:
        return
    await state.clear()
    uid = message.from_user.id
    media = message.audio or message.voice or message.video or message.video_note
    if (media.file_size or 0) > 20 * 1024 * 1024:
        await message.answer(t(lang, "file_too_big_in"))
        return
    if not await _begin_job(message, uid, lang):
        return
    tmpdir = tempfile.mkdtemp()
    try:
        async with Wait(message, t(lang, "recognizing"), ChatAction.TYPING):
            ext = ".ogg" if message.voice else (os.path.splitext(getattr(media, "file_name", None) or "")[1]
                                                or (".mp4" if (message.video or message.video_note) else ".mp3"))
            path = os.path.join(tmpdir, f"in_{media.file_unique_id}{ext}")
            await message.bot.download(media, destination=path)
            async with timed("musiqa aniqlash (fayl)", uid):
                result = await recognize_music(path)
        await log_action(uid, "[media]", "recognize")
        if result and result.get("found"):
            await show_recognized(message, uid, lang, result)
        else:
            await _reply_not_recognized(message, lang, result or {})
    except Exception as e:
        logger.exception("media_recognize xatosi")
        await message.answer(t(lang, "err_generic_e", e=str(e)[:200]))
    finally:
        _busy.discard(uid)
        shutil.rmtree(tmpdir, ignore_errors=True)


# ==================== LINK YOKI QO'SHIQ NOMI ====================


@router.callback_query(F.data.startswith("pick_"))
async def pick_result(callback: CallbackQuery):
    await callback.answer()
    uid = callback.from_user.id
    lang = await get_lang(callback.from_user)
    payload = callback.data.split("_", 1)[1]
    results = store.get(f"{uid}:results") or []
    r = None
    if payload.isdigit():                                   # eski ko'rinish: indeks
        if int(payload) < len(results):
            r = results[int(payload)]
    else:                                                   # yangi ko'rinish: YouTube video ID — xotira shart emas
        r = next((x for x in results if x.get("id") == payload), None)
        if not r and _YT_ID.match(payload):
            r = {"url": f"https://www.youtube.com/watch?v={payload}", "duration": 0}
    if not r:
        r = await _resolve_pick_from_markup(callback)       # oxirgi chora: tugma matnidan qayta qidirish
    if not r:
        await callback.message.answer(t(lang, "expired"))
        return
    await deliver_audio(callback.message, uid, lang, r["url"], int(r.get("duration") or 0))


@router.callback_query(F.data == "rec_dl")
async def recognized_download(callback: CallbackQuery):
    """Aniqlangan qo'shiqni YouTube'dan topib, audio sifatida yuboradi."""
    await callback.answer()
    uid = callback.from_user.id
    lang = await get_lang(callback.from_user)
    rec = _rec_from_message(callback.message) or store.get(f"{uid}:rec")
    if not rec:
        await callback.message.answer(t(lang, "expired"))
        return
    query = f"{rec['artist']} {rec['title']}"
    async with Wait(callback.message, t(lang, "searching"), ChatAction.TYPING):
        results = await search_media(query, limit=5)
    best = pick_best_result(query, results)
    if not best:
        await callback.message.answer(t(lang, "not_found"))
        return
    await deliver_audio(callback.message, uid, lang, best["url"], int(best.get("duration") or 0))


# ==================== AUDIO YUBORISH ====================

async def deliver_audio(message, uid: int, lang: str, url: str, duration: int = 0):
    """Qo'shiqni audio qilib yuboradi (keshda bo'lsa — qayta yuklamaydi)."""
    if duration and duration > MAX_AUDIO_MINUTES * 60:
        await message.answer(t(lang, "too_long", max=MAX_AUDIO_MINUTES))
        return
    if not await _begin_job(message, uid, lang):
        return
    file_path = None
    try:
        async with Wait(message, t(lang, "downloading_audio", fmt=AUDIO_FORMAT.upper()), ChatAction.UPLOAD_DOCUMENT) as w:
            ck = cache_key("a", AUDIO_FORMAT, url)
            cached = await get_cached(ck)
            if cached:
                try:
                    await message.answer_audio(cached[0])
                    await log_action(uid, url, "download")
                    return
                except Exception:
                    await drop_cached(ck)

            async with timed("audio yuklash", uid):
                file_path, title = await download_audio(url, AUDIO_FORMAT, max_duration=MAX_AUDIO_MINUTES * 60)
            if not file_path:
                if title == "TOO_LONG":
                    await message.answer(t(lang, "too_long", max=MAX_AUDIO_MINUTES))
                else:
                    await message.answer(t(lang, "ffmpeg_missing") if _is_ffmpeg_error(title) else f"❌ {title}")
                return
            if os.path.getsize(file_path) > TG_FILE_LIMIT_MB * 1024 * 1024:
                await message.answer(t(lang, "too_big"))
                return
            title = _clean_title(title)
            w.set(t(lang, "uploading"), ChatAction.UPLOAD_DOCUMENT)
            try:
                sent = await message.answer_audio(FSInputFile(file_path), title=title)
            except Exception as e:
                logger.warning("audio yuborilmadi: %s", e)
                await message.answer(t(lang, "err_send_failed"))
                return
            if sent and sent.audio:
                await put_cached(ck, sent.audio.file_id, title)
            await log_action(uid, url, "download")
    except Exception as e:
        logger.exception("deliver_audio xatosi")
        await message.answer(t(lang, "err_generic_e", e=str(e)[:200]))
    finally:
        _busy.discard(uid)
        if file_path:
            _rm_tmp(file_path)


# ==================== HAVOLADAN ANIQLASH ====================

async def _recognize_link(message: Message, uid: int, lang: str, url: str):
    """Havoladan faqat 60 soniyalik audio parcha olib, qo'shiqni aniqlaydi."""
    if not await is_public_url(url):
        await message.answer(t(lang, "err_invalid_link"))
        return
    if not await _begin_job(message, uid, lang):
        return
    snippet = None
    try:
        async with Wait(message, t(lang, "recognizing"), ChatAction.TYPING):
            snippet, err = await download_audio_snippet(url, seconds=60)
            if not snippet:
                await message.answer(t(lang, "ffmpeg_missing") if _is_ffmpeg_error(err) else f"❌ {err}")
                return
            result = await recognize_music(snippet)
        await log_action(uid, url, "recognize")
        if result and result.get("found"):
            await show_recognized(message, uid, lang, result)
        else:
            await _reply_not_recognized(message, lang, result or {})
    except Exception as e:
        logger.exception("link_recognize xatosi")
        await message.answer(t(lang, "err_generic_e", e=str(e)[:200]))
    finally:
        _busy.discard(uid)
        if snippet:
            _rm_tmp(snippet)


# ==================== MENYU VA MATN ====================

@router.message(F.text.in_(BTN_FIND_TEXTS))
async def find_menu(message: Message, state: FSMContext):
    await state.clear()
    lang = await gate(message)
    if not lang:
        return
    await message.answer(t(lang, "find_prompt"), parse_mode="HTML")


@router.message(F.text)
async def text_handler(message: Message, state: FSMContext):
    if await state.get_state() is not None:
        return
    lang = await gate(message)
    if not lang:
        return
    uid = message.from_user.id
    text = message.text.strip()

    if is_url(text):
        url = extract_url(text)
        if not is_valid_url(url):
            await message.answer(t(lang, "err_invalid_link"))
            return
        await _recognize_link(message, uid, lang, url)
        return

    # Qo'shiq nomi bo'yicha qidirish
    if not await _begin_job(message, uid, lang):
        return
    try:
        async with Wait(message, t(lang, "searching"), ChatAction.TYPING):
            results = await search_media(text, limit=5)
        if not results:
            await message.answer(t(lang, "not_found"))
            return
        store[f"{uid}:results"] = results
        await log_action(uid, text, "music")
        await message.answer(t(lang, "results_all"), parse_mode="HTML", reply_markup=search_results_kb(results))
    finally:
        _busy.discard(uid)
