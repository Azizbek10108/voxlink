import asyncio
import html
import logging
import os
import shutil
import tempfile
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

from aiogram import Router, F
from aiogram.enums import ChatAction
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, FSInputFile
from sqlalchemy import select, func, and_

from config import (
    ADMIN_IDS, HOURLY_LIMIT, MAX_AUDIO_MINUTES, MAX_VIDEO_MINUTES, TG_FILE_LIMIT_MB, REQUIRED_CHANNEL, CHANNEL_NAME,
)
from database import async_session, User, SearchLog
from keyboards.buttons import (
    user_main_menu, language_kb, search_results_kb, link_actions_kb, recognized_actions_kb, subscribe_kb,
    BTN_RECOGNIZE_TEXTS, BTN_LYRICS_TEXTS, BTN_LANGUAGE_TEXTS,
)
from locales.texts import t
from utils.downloader import (
    is_url, extract_url, is_valid_url, search_media, get_video_info, download_audio, download_audio_snippet,
    download_video_light,
    recognize_music, pick_best_result,
)
from utils.filecache import cache_key, get_cached, put_cached, drop_cached
from utils.lyrics import get_lyrics, find_song_by_lyrics
from utils.memstore import TTLStore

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


class LyricsState(StatesGroup):
    waiting_query = State()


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
                lang = tg_user.language_code if tg_user.language_code in ("uz", "ru", "en", "es", "tr", "de") else "uz"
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


async def _begin_job(message: Message, uid: int, lang: str) -> bool:
    """Og'ir ish boshlashdan oldin tekshiruvlar: limit va band emasligi. True — boshlash mumkin."""
    if uid in _busy:
        await message.answer(t(lang, "busy"))
        return False
    async with timed("baza: limit tekshiruvi", uid):
        limited = await over_limit(uid)
    if limited:
        await message.answer(t(lang, "rate_limit", limit=HOURLY_LIMIT))
        return False
    _busy.add(uid)
    return True


# ==================== AUDIO YUBORISH (yuklab olish) ====================

async def deliver_audio(message: Message, uid: int, lang: str, url: str, duration: int = 0, info_json: str = None):
    """Linkdan MP3 yuklab, foydalanuvchiga yuboradi (keshdan bo'lsa — qayta yuklamaydi)."""
    if duration and duration > MAX_AUDIO_MINUTES * 60:
        await message.answer(t(lang, "too_long", max=MAX_AUDIO_MINUTES))
        return
    if not await _begin_job(message, uid, lang):
        return
    progress = None
    file_path = None
    try:
        await message.bot.send_chat_action(message.chat.id, ChatAction.UPLOAD_DOCUMENT)
        progress = await message.answer(t(lang, "downloading_audio", fmt=AUDIO_FORMAT.upper()))
        ck = cache_key("a", AUDIO_FORMAT, url)
        cached = await get_cached(ck)
        if cached:
            try:
                await message.answer_audio(cached[0])
                await log_action(uid, url, "download")
                return
            except Exception:
                await drop_cached(ck)  # file_id eskirgan — qaytadan yuklaymiz

        async with timed("MP3 yuklash+konvertatsiya", uid):
            file_path, title = await download_audio(url, AUDIO_FORMAT, info_json=info_json)
        if not file_path:
            await message.answer(t(lang, "ffmpeg_missing") if _is_ffmpeg_error(title) else f"❌ {title}")
            return
        if os.path.getsize(file_path) > TG_FILE_LIMIT_MB * 1024 * 1024:
            await message.answer(t(lang, "too_big"))
            return
        title = _clean_title(title)
        try:
            async with timed("Telegram'ga yuborish (audio)", uid):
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
        if progress:
            try:
                await progress.delete()
            except Exception:
                pass


# ==================== YENGIL VIDEO (480p gacha, 50 MB gacha) ====================

async def deliver_video(message: Message, uid: int, lang: str, url: str, duration: int = 0, info_json: str = None):
    """Linkdan yengil video (480p gacha, ~49 MB gacha, qayta kodlashsiz) yuklab yuboradi."""
    if duration and duration > MAX_VIDEO_MINUTES * 60:
        await message.answer(t(lang, "video_too_long", max=MAX_VIDEO_MINUTES))
        return
    if not await _begin_job(message, uid, lang):
        return
    progress = None
    file_path = None
    try:
        await message.bot.send_chat_action(message.chat.id, ChatAction.UPLOAD_VIDEO)
        progress = await message.answer(t(lang, "downloading_video"))
        ck = cache_key("v", "lite", url)
        cached = await get_cached(ck)
        if cached:
            try:
                await message.answer_video(cached[0], supports_streaming=True)
                await log_action(uid, url, "video")
                return
            except Exception:
                await drop_cached(ck)

        async with timed("video yuklash", uid):
            file_path, title = await download_video_light(url, TG_FILE_LIMIT_MB, info_json=info_json)
        if not file_path:
            if title == "TOO_BIG":
                await message.answer(t(lang, "too_big"))
            elif _is_ffmpeg_error(title):
                await message.answer(t(lang, "ffmpeg_missing"))
            else:
                await message.answer(f"❌ {title}")
            return
        if os.path.getsize(file_path) > TG_FILE_LIMIT_MB * 1024 * 1024:
            await message.answer(t(lang, "too_big"))
            return
        title = _clean_title(title)
        try:
            async with timed("Telegram'ga yuborish (video)", uid):
                sent = await message.answer_video(FSInputFile(file_path), caption=title[:200], supports_streaming=True)
        except Exception as e:
            logger.warning("video yuborilmadi: %s", e)
            await message.answer(t(lang, "err_send_failed"))
            return
        if sent and sent.video:
            await put_cached(ck, sent.video.file_id, title)
        await log_action(uid, url, "video")
    except Exception as e:
        logger.exception("deliver_video xatosi")
        await message.answer(t(lang, "err_generic_e", e=str(e)[:200]))
    finally:
        _busy.discard(uid)
        if file_path:
            _rm_tmp(file_path)
        if progress:
            try:
                await progress.delete()
            except Exception:
                pass


# ==================== MUSIQA ANIQLASH ====================

async def show_recognized(message: Message, uid: int, lang: str, result: dict):
    title, artist, cover = result.get("title", ""), result.get("artist", ""), result.get("cover", "")
    store[f"{uid}:rec"] = {"title": title, "artist": artist}
    text = t(lang, "recognized", title=html.escape(title), artist=html.escape(artist))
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


@router.message(F.text.in_(BTN_RECOGNIZE_TEXTS))
async def recognize_menu(message: Message, state: FSMContext):
    await state.clear()
    lang = await gate(message)
    if lang:
        await message.answer(t(lang, "recognize_prompt"))


# ==================== QO'SHIQ MATNI ====================

@router.message(F.text.in_(BTN_LYRICS_TEXTS))
async def lyrics_menu(message: Message, state: FSMContext):
    lang = await gate(message)
    if not lang:
        return
    await state.set_state(LyricsState.waiting_query)
    await message.answer(t(lang, "lyrics_search_prompt"), parse_mode="HTML")


async def send_lyrics(message: Message, lang: str, data: dict):
    title, artist, lyrics = data.get("title", ""), data.get("artist", ""), data.get("lyrics", "")
    if not data.get("found") or not lyrics:
        await message.answer(t(lang, "lyrics_not_found"))
        return
    text = f"🎵 <b>{html.escape(title)}</b>\n👤 {html.escape(artist)}\n\n{html.escape(lyrics)}"
    await message.answer(text[:4000], parse_mode="HTML")


@router.message(LyricsState.waiting_query, F.text)
async def lyrics_query(message: Message, state: FSMContext):
    lang = await gate(message)
    if not lang:
        return
    await state.clear()
    query = message.text.strip()
    if await over_limit(message.from_user.id):
        await message.answer(t(lang, "rate_limit", limit=HOURLY_LIMIT))
        return
    msg = await message.answer(t(lang, "lyrics_loading"))
    # 4+ so'z — qo'shiq matnidan parcha deb olinadi (asl qo'shiqni topadi), aks holda nom sifatida qidiriladi
    if len(query.split()) >= 4:
        data = await find_song_by_lyrics(query)
        if not (data and data.get("found") and data.get("lyrics")):
            data = await get_lyrics(query)
    else:
        data = await get_lyrics(query)
        if not (data and data.get("found")):
            data = await find_song_by_lyrics(query)
    await log_action(message.from_user.id, query, "lyrics")
    try:
        await msg.delete()
    except Exception:
        pass
    await send_lyrics(message, lang, data or {})


@router.callback_query(F.data == "rec_lyr")
async def recognized_lyrics(callback: CallbackQuery):
    await callback.answer()
    lang = await get_lang(callback.from_user)
    rec = store.get(f"{callback.from_user.id}:rec")
    if not rec:
        await callback.message.answer(t(lang, "expired"))
        return
    async with timed("qo'shiq matni", callback.from_user.id):
        data = await get_lyrics(f"{rec['artist']} {rec['title']}", artist=rec["artist"], title=rec["title"])
    await send_lyrics(callback.message, lang, data or {})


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
    msg = await message.answer(t(lang, "recognizing"))
    tmpdir = tempfile.mkdtemp()
    try:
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
        try:
            await msg.delete()
        except Exception:
            pass


# ==================== LINK YOKI QO'SHIQ NOMI ====================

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
        msg = await message.answer(t(lang, "getting_info"))
        async with timed("havola ma'lumoti (yt-dlp)", uid):
            info = await get_video_info(url)
        try:
            await msg.delete()
        except Exception:
            pass
        if info.get("error") or not info.get("title"):
            await message.answer(t(lang, "err_info_not_received", err=info.get("error", "?")))
            return
        store[f"{uid}:link"] = url
        store[f"{uid}:info"] = info
        dur = int(info.get("duration") or 0)
        await message.answer(
            t(lang, "link_info", title=html.escape(info["title"]), dur=f"{dur // 60}:{dur % 60:02d}"),
            parse_mode="HTML", reply_markup=link_actions_kb(lang),
        )
        return

    # Oddiy matn — qo'shiq nomi bo'yicha qidirish
    await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    msg = await message.answer(t(lang, "searching"))
    async with timed("qidiruv (yt-dlp)", uid):
        results = await search_media(text, limit=5)
    try:
        await msg.delete()
    except Exception:
        pass
    if not results:
        await message.answer(t(lang, "not_found"))
        return
    store[f"{uid}:results"] = results
    await log_action(uid, text, "music")
    await message.answer(t(lang, "results_all"), parse_mode="HTML", reply_markup=search_results_kb(results))


@router.callback_query(F.data.startswith("pick_"))
async def pick_result(callback: CallbackQuery):
    await callback.answer()
    uid = callback.from_user.id
    lang = await get_lang(callback.from_user)
    results = store.get(f"{uid}:results")
    try:
        r = results[int(callback.data.split("_", 1)[1])]
    except Exception:
        await callback.message.answer(t(lang, "expired"))
        return
    await deliver_audio(callback.message, uid, lang, r["url"], int(r.get("duration") or 0))


@router.callback_query(F.data == "dl_audio")
async def link_download(callback: CallbackQuery):
    await callback.answer()
    uid = callback.from_user.id
    lang = await get_lang(callback.from_user)
    url = store.get(f"{uid}:link")
    if not url:
        await callback.message.answer(t(lang, "expired"))
        return
    info = store.get(f"{uid}:info") or {}
    await deliver_audio(callback.message, uid, lang, url, int(info.get("duration") or 0), info.get("_json"))


@router.callback_query(F.data == "dl_video")
async def link_video(callback: CallbackQuery):
    await callback.answer()
    uid = callback.from_user.id
    lang = await get_lang(callback.from_user)
    url = store.get(f"{uid}:link")
    if not url:
        await callback.message.answer(t(lang, "expired"))
        return
    info = store.get(f"{uid}:info") or {}
    await deliver_video(callback.message, uid, lang, url, int(info.get("duration") or 0), info.get("_json"))


@router.callback_query(F.data == "dl_recog")
async def link_recognize(callback: CallbackQuery):
    await callback.answer()
    uid = callback.from_user.id
    lang = await get_lang(callback.from_user)
    url = store.get(f"{uid}:link")
    if not url:
        await callback.message.answer(t(lang, "expired"))
        return
    if not await _begin_job(callback.message, uid, lang):
        return
    msg = await callback.message.answer(t(lang, "recognizing"))
    file_path = None
    try:
        file_path, err = await download_audio_snippet(url, seconds=60)
        if not file_path:
            await callback.message.answer(t(lang, "ffmpeg_missing") if _is_ffmpeg_error(err) else f"❌ {err}")
            return
        async with timed("musiqa aniqlash (havola)", uid):
            result = await recognize_music(file_path)
        await log_action(uid, url, "recognize")
        if result and result.get("found"):
            await show_recognized(callback.message, uid, lang, result)
        else:
            await _reply_not_recognized(callback.message, lang, result or {})
    except Exception as e:
        logger.exception("link_recognize xatosi")
        await callback.message.answer(t(lang, "err_generic_e", e=str(e)[:200]))
    finally:
        _busy.discard(uid)
        if file_path:
            _rm_tmp(file_path)
        try:
            await msg.delete()
        except Exception:
            pass


@router.callback_query(F.data == "rec_dl")
async def recognized_download(callback: CallbackQuery):
    """Aniqlangan qo'shiqni YouTube'dan topib, audio sifatida yuboradi."""
    await callback.answer()
    uid = callback.from_user.id
    lang = await get_lang(callback.from_user)
    rec = store.get(f"{uid}:rec")
    if not rec:
        await callback.message.answer(t(lang, "expired"))
        return
    query = f"{rec['artist']} {rec['title']}"
    results = await search_media(query, limit=5)
    best = pick_best_result(query, results)
    if not best:
        await callback.message.answer(t(lang, "not_found"))
        return
    await deliver_audio(callback.message, uid, lang, best["url"], int(best.get("duration") or 0))
