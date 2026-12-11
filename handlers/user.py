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
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, FSInputFile, LinkPreviewOptions, ReplyParameters
from sqlalchemy import select, func, and_, update

from config import (
    ADMIN_IDS, HOURLY_LIMIT, MAX_AUDIO_MINUTES, MAX_VIDEO_MINUTES, TG_FILE_LIMIT_MB, REQUIRED_CHANNEL, CHANNEL_NAME,
)
from database import async_session, User, SearchLog, Job, Complaint
from keyboards.buttons import (
    user_main_menu, language_kb, search_results_kb, link_actions_kb, recognized_actions_kb, subscribe_kb,
    BTN_FIND_TEXTS, BTN_COMPLAINT_TEXTS, BTN_LANGUAGE_TEXTS, complaint_admin_kb,
)
from locales.texts import t
from utils.downloader import (
    is_url, extract_url, is_valid_url, search_media, get_video_info, download_audio, download_audio_snippet,
    download_video_light,
    recognize_music, pick_best_result,
)
from utils import blackbox
from utils.downloader import queue_waiting, queue_running
from utils.filecache import cache_key, get_cached, put_cached, drop_cached
from utils.lyrics import get_lyrics, find_song_by_lyrics
from utils.memstore import TTLStore
from utils.wait import Wait, Target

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


MAX_QUEUE = int(os.environ.get("MAX_QUEUE", "8"))                 # shundan ko'p so'rov navbatda bo'lsa — yangisi rad etiladi
MEM_GUARD = float(os.environ.get("MEM_GUARD", "0.90"))            # xotira shu ulushdan oshsa (va ish ketayotgan bo'lsa) — yangisi rad etiladi


async def _admit(message, lang: str) -> bool:
    """Ko'p odam kirganda bot qulamasligi uchun: navbat juda uzun yoki xotira to'lay deb tursa — yangi og'ir so'rov
    jimgina osilib qolmaydi, balki muloyim xabar bilan rad etiladi (hech narsa buzilmaydi, foydalanuvchi keyinroq urinadi)."""
    ratio = blackbox.memory_ratio()
    if queue_waiting() >= MAX_QUEUE or (ratio is not None and ratio >= MEM_GUARD and queue_running() >= 1):
        await message.answer(t(lang, "queue_full"))
        return False
    return True


async def _begin_job(message, uid: int, lang: str, force: bool = False) -> bool:
    """Og'ir ish boshlashdan oldin tekshiruvlar: limit va band emasligi. True — boshlash mumkin.
    force=True — server qayta ishga tushgandan keyin ishni TIKLASH: foydalanuvchini qayta tekshirmaymiz."""
    if force:
        _busy.add(uid)
        return True
    if uid in _busy:
        await message.answer(t(lang, "busy"))
        return False
    if not await _admit(message, lang):
        return False
    async with timed("baza: limit tekshiruvi", uid):
        limited = await over_limit(uid)
    if limited:
        await message.answer(t(lang, "rate_limit", limit=HOURLY_LIMIT))
        return False
    _busy.add(uid)
    return True


# ==================== TIKLASH: tugma ma'lumotlari xabarning o'zidan ====================
# Ma'lumotlar xotirada (store) saqlanadi — server qayta ishga tushsa yoki 30 daqiqa o'tsa yo'qoladi.
# Shuning uchun tugma bosilganda ma'lumot avval XABARNING O'ZIDAN tiklanadi (havola, aniqlangan qo'shiq, video ID).

def _url_from_message(message) -> str:
    """Xabardagi yashirin havolani (text_link) qaytaradi — havola ma'lumoti xabarining sarlavhasida saqlanadi."""
    for ents in (getattr(message, "entities", None), getattr(message, "caption_entities", None)):
        for e in ents or []:
            if e.type == "text_link" and e.url:
                return e.url
    return ""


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


# ==================== ISHLAR HISOBI (server qayta ishga tushsa ham so'rov yo'qolmasin) ====================
# Har bir yuklash bazaga yoziladi va har ~20 soniyada "tirikman" belgisi yangilanadi. Server o'lsa belgi to'xtaydi —
# keyingi ishga tushgan nusxa shu "yetim" ishni topib, foydalanuvchiga xabar berib, AVTOMATIK davom ettiradi.

JOB_HEARTBEAT_S = 20      # tirik ish belgisi oralig'i
JOB_STALE_S = 90          # shuncha vaqt belgi yo'q bo'lsa — ish yetim (server o'lgan)
JOB_MAX_AGE_MIN = 30      # bundan eski ishlar tiklanmaydi
JOB_MAX_ATTEMPTS = 2      # eng ko'pi bilan necha marta tiklanadi
_last_cleanup = {"t": None}   # None — hali tozalanmagan
# Shu jarayonning O'ZIDA hozir bajarilayotgan ishlar. Reaper ularni "yetim" deb adashmasligi kerak
# (aks holda baza yozuvi kechiksa, tirik ish ikki marta boshlanib ketardi).
_active_jobs: dict = {}      # {job_id: "audio:https://..."}


def active_jobs_summary() -> list:
    return list(_active_jobs.values())


async def _job_set_msg(job_id, message_id) -> None:
    """Foydalanuvchiga ko'rsatilgan progress xabarining ID'sini saqlaydi — tiklashda eskirgan xabar tozalanadi."""
    if job_id is None or not message_id:
        return
    try:
        async with async_session() as session:
            await session.execute(update(Job).where(Job.id == job_id).values(msg_id=message_id))
            await session.commit()
    except Exception as e:  # noqa: BLE001
        logger.warning("job msg_id yozilmadi: %s", e)


async def _job_create(uid: int, chat_id: int, lang: str, kind: str, url: str):
    try:
        async with async_session() as session:
            job = Job(user_id=uid, chat_id=chat_id, lang=lang, kind=kind, url=url[:1000], status="running")
            session.add(job)
            await session.commit()
            return job.id
    except Exception as e:  # noqa: BLE001
        logger.warning("job yozilmadi: %s", e)
        return None


async def _job_heartbeat(job_id: int):
    try:
        while True:
            await asyncio.sleep(JOB_HEARTBEAT_S)
            async with async_session() as session:
                await session.execute(update(Job).where(Job.id == job_id).values(heartbeat=datetime.utcnow()))
                await session.commit()
    except asyncio.CancelledError:
        pass
    except Exception as e:  # noqa: BLE001
        logger.warning("job heartbeat xatosi: %s", e)


async def _job_finish(job_id, status: str):
    if job_id is None:
        return
    try:
        async with async_session() as session:
            await session.execute(update(Job).where(Job.id == job_id).values(status=status, heartbeat=datetime.utcnow()))
            await session.commit()
    except Exception as e:  # noqa: BLE001
        logger.warning("job yopilmadi: %s", e)


async def _run_recovered(bot, job):
    target = Target(bot, job.chat_id)
    fn = deliver_video if job.kind == "video" else deliver_audio
    await fn(target, job.user_id, job.lang, job.url, 0, None, job_id=job.id, force=True)


async def _reap_once(bot):
    """Yetim (tirik belgisi to'xtagan) ishlarni topib, tiklaydi yoki — juda eski bo'lsa — foydalanuvchiga xabar beradi."""
    now = datetime.utcnow()
    stale_before = now - timedelta(seconds=JOB_STALE_S)
    oldest = now - timedelta(minutes=JOB_MAX_AGE_MIN)
    async with async_session() as session:
        jobs = (await session.execute(
            select(Job).where(Job.status == "running", Job.heartbeat < stale_before)
        )).scalars().all()
    for job in jobs:
        if job.id in _active_jobs:        # bu ish SHU jarayonda hozir bajarilyapti (faqat baza yozuvi kechikkan) — tegilmaydi
            continue
        if job.msg_id:                    # o'lgan nusxadan qolgan "yuklanmoqda... 12 s" xabarini tozalaymiz
            try:
                await bot.delete_message(job.chat_id, job.msg_id)
            except Exception:
                pass
        if job.created_at < oldest or job.attempts >= JOB_MAX_ATTEMPTS:
            await _job_finish(job.id, "failed")
            try:
                await bot.send_message(job.chat_id, t(job.lang, "job_lost"))
            except Exception:
                pass
            continue
        async with async_session() as session:       # "men oldim" — boshqa nusxa bir xil ishni ikki marta bajarmasligi uchun
            res = await session.execute(
                update(Job).where(Job.id == job.id, Job.status == "running", Job.heartbeat < stale_before)
                .values(attempts=Job.attempts + 1, heartbeat=now)
            )
            await session.commit()
        if (res.rowcount or 0) != 1:
            continue
        try:
            await bot.send_message(job.chat_id, t(job.lang, "job_resumed"))
        except Exception:
            pass
        task = asyncio.create_task(_run_recovered(bot, job))
        _bg_tasks.add(task)
        task.add_done_callback(_bg_tasks.discard)
    # baza to'lib ketmasligi uchun: 2 kundan eski tugagan yozuvlar o'chiriladi (6 soatda bir marta)
    if _last_cleanup["t"] is None or time.monotonic() - _last_cleanup["t"] > 6 * 3600:
        _last_cleanup["t"] = time.monotonic()
        try:
            from sqlalchemy import delete
            async with async_session() as session:
                await session.execute(delete(Job).where(Job.status != "running", Job.created_at < now - timedelta(days=2)))
                await session.commit()
        except Exception:
            pass


async def job_reaper_loop(bot, interval: float = 30):
    """main.py ishga tushiradi: har 30 soniyada yetim ishlarni tekshiradi."""
    while True:
        await asyncio.sleep(interval)
        try:
            await _reap_once(bot)
        except Exception as e:  # noqa: BLE001
            logger.warning("reaper xatosi: %s", e)


# ==================== AUDIO YUBORISH (yuklab olish) ====================

async def deliver_audio(message, uid: int, lang: str, url: str, duration: int = 0, info_json: str = None,
                        job_id: int = None, force: bool = False):
    """Linkdan MP3/M4A yuklab, foydalanuvchiga yuboradi (keshdan bo'lsa — qayta yuklamaydi). `message` — Message yoki Target."""
    if duration and duration > MAX_AUDIO_MINUTES * 60:
        await message.answer(t(lang, "too_long", max=MAX_AUDIO_MINUTES))
        return
    if not await _begin_job(message, uid, lang, force=force):
        return
    job_id = job_id or await _job_create(uid, message.chat.id, lang, "audio", url)
    if job_id:
        _active_jobs[job_id] = f"audio:{url[:70]}"
    hb = asyncio.create_task(_job_heartbeat(job_id)) if job_id else None
    file_path = None
    ok = False
    interrupted = False
    try:
        async with Wait(message, t(lang, "downloading_audio", fmt=AUDIO_FORMAT.upper()), ChatAction.UPLOAD_DOCUMENT) as w:
            await _job_set_msg(job_id, w.msg.message_id if w.msg else None)
            ck = cache_key("a", AUDIO_FORMAT, url)
            cached = await get_cached(ck)
            if cached:
                try:
                    await message.answer_audio(cached[0])
                    await log_action(uid, url, "download")
                    ok = True
                    return
                except Exception:
                    await drop_cached(ck)  # file_id eskirgan — qaytadan yuklaymiz

            async with timed("MP3 yuklash+konvertatsiya", uid):
                file_path, title = await download_audio(url, AUDIO_FORMAT, info_json=info_json,
                                                        max_duration=MAX_AUDIO_MINUTES * 60)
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
                async with timed("Telegram'ga yuborish (audio)", uid):
                    sent = await message.answer_audio(FSInputFile(file_path), title=title)
            except Exception as e:
                logger.warning("audio yuborilmadi: %s", e)
                await message.answer(t(lang, "err_send_failed"))
                return
            if sent and sent.audio:
                await put_cached(ck, sent.audio.file_id, title)
            await log_action(uid, url, "download")
            ok = True
    except asyncio.CancelledError:
        interrupted = True      # server to'xtayapti — ish "running" holatida qoladi va keyin avtomatik tiklanadi
        raise
    except Exception as e:
        logger.exception("deliver_audio xatosi")
        await message.answer(t(lang, "err_generic_e", e=str(e)[:200]))
    finally:
        _busy.discard(uid)
        _active_jobs.pop(job_id, None)
        if file_path:
            _rm_tmp(file_path)
        if hb:
            hb.cancel()
        if not interrupted:
            await _job_finish(job_id, "done" if ok else "failed")


# ==================== YENGIL VIDEO (VIDEO_MAX_HEIGHT gacha, 50 MB gacha) ====================

async def deliver_video(message, uid: int, lang: str, url: str, duration: int = 0, info_json: str = None,
                        job_id: int = None, force: bool = False):
    """Linkdan yengil video (qayta kodlashsiz, ~49 MB gacha) yuklab yuboradi. `message` — Message yoki Target."""
    if duration and duration > MAX_VIDEO_MINUTES * 60:
        await message.answer(t(lang, "video_too_long", max=MAX_VIDEO_MINUTES))
        return
    if not await _begin_job(message, uid, lang, force=force):
        return
    job_id = job_id or await _job_create(uid, message.chat.id, lang, "video", url)
    if job_id:
        _active_jobs[job_id] = f"video:{url[:70]}"
    hb = asyncio.create_task(_job_heartbeat(job_id)) if job_id else None
    file_path = None
    ok = False
    interrupted = False
    try:
        async with Wait(message, t(lang, "downloading_video"), ChatAction.UPLOAD_VIDEO) as w:
            await _job_set_msg(job_id, w.msg.message_id if w.msg else None)
            ck = cache_key("v", "lite", url)
            cached = await get_cached(ck)
            if cached:
                try:
                    await message.answer_video(cached[0], supports_streaming=True)
                    await log_action(uid, url, "video")
                    ok = True
                    return
                except Exception:
                    await drop_cached(ck)

            async with timed("video yuklash", uid):
                file_path, title = await download_video_light(url, TG_FILE_LIMIT_MB, info_json=info_json,
                                                              max_duration=MAX_VIDEO_MINUTES * 60)
            if not file_path:
                if title == "TOO_BIG":
                    await message.answer(t(lang, "too_big"))
                elif title == "TOO_LONG":
                    await message.answer(t(lang, "video_too_long", max=MAX_VIDEO_MINUTES))
                elif _is_ffmpeg_error(title):
                    await message.answer(t(lang, "ffmpeg_missing"))
                else:
                    await message.answer(f"❌ {title}")
                return
            if os.path.getsize(file_path) > TG_FILE_LIMIT_MB * 1024 * 1024:
                await message.answer(t(lang, "too_big"))
                return
            title = _clean_title(title)
            w.set(t(lang, "uploading"), ChatAction.UPLOAD_VIDEO)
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
            ok = True
    except asyncio.CancelledError:
        interrupted = True
        raise
    except Exception as e:
        logger.exception("deliver_video xatosi")
        await message.answer(t(lang, "err_generic_e", e=str(e)[:200]))
    finally:
        _busy.discard(uid)
        _active_jobs.pop(job_id, None)
        if file_path:
            _rm_tmp(file_path)
        if hb:
            hb.cancel()
        if not interrupted:
            await _job_finish(job_id, "done" if ok else "failed")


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


@router.message(F.text.in_(BTN_FIND_TEXTS))
async def find_menu(message: Message, state: FSMContext):
    """Bitta tugma: musiqa aniqlash VA qo'shiq matni.
    Audio/ovoz/video yuborilsa — aniqlanadi (holatsiz ishlaydi); matn yozilsa — nom yoki matn parchasi bo'yicha matn qidiriladi."""
    lang = await gate(message)
    if not lang:
        return
    await state.set_state(LyricsState.waiting_query)
    await message.answer(t(lang, "find_prompt"), parse_mode="HTML")


# ==================== SHIKOYAT ====================
# Foydalanuvchi yozadi (matn yoki media) -> bazaga saqlanadi -> TO'LIQ barcha adminlarga yuboriladi -> admin javob beradi.
COMPLAINT_HOURLY_LIMIT = 5


class ComplaintState(StatesGroup):
    waiting = State()


def _complaint_kind(m) -> str:
    for name in ("photo", "video", "video_note", "voice", "audio", "document", "animation", "sticker", "contact", "location"):
        if getattr(m, name, None):
            return name
    return "text"


def _complaint_header(c) -> str:
    name = html.escape(c.full_name or "-")
    who = f'<a href="tg://user?id={c.user_id}">{name}</a>' + (f" (@{html.escape(c.username)})" if c.username else "")
    return (f"📝 <b>Yangi shikoyat #{c.id}</b>\n👤 {who}\n"
            f"🆔 <code>{c.user_id}</code> • 🌐 {c.lang} • 📅 {c.created_at:%Y-%m-%d %H:%M} UTC\n📎 Turi: {c.kind}")


async def _send_complaint_to_admins(bot, c, message) -> int:
    """Shikoyatni BARCHA adminlarga to'liq yuboradi. Matn qisqa bo'lsa — to'g'ridan-to'g'ri xabar ichida;
    media yoki uzun matn bo'lsa — asl xabar nusxalanadi (hech narsa kesilmaydi) va ma'lumot xabari unga javob sifatida keladi."""
    inline_text = c.kind == "text" and len(c.body) <= 3000
    header = _complaint_header(c)
    sent = 0
    for admin_id in ADMIN_IDS:
        try:
            reply_params = None
            if not inline_text:
                copied = await bot.copy_message(admin_id, message.chat.id, message.message_id)
                reply_params = ReplyParameters(message_id=copied.message_id)
            text = header + (f"\n\n{html.escape(c.body)}" if inline_text else "\n\n⬆️ Asl xabar yuqorida (to'liq).")
            await bot.send_message(admin_id, text, parse_mode="HTML", reply_markup=complaint_admin_kb(c.id),
                                   reply_parameters=reply_params)
            sent += 1
        except Exception as e:  # noqa: BLE001
            logger.warning("shikoyat adminga yuborilmadi (%s): %s", admin_id, e)
    return sent


@router.message(F.text.in_(BTN_COMPLAINT_TEXTS))
async def complaint_menu(message: Message, state: FSMContext):
    lang = await gate(message)
    if not lang:
        return
    if not ADMIN_IDS:
        await state.clear()
        await message.answer(t(lang, "complaint_unavailable"))
        return
    await state.set_state(ComplaintState.waiting)
    await message.answer(t(lang, "complaint_prompt"), parse_mode="HTML")


@router.message(ComplaintState.waiting)
async def complaint_receive(message: Message, state: FSMContext):
    lang = await gate(message)
    if not lang:
        return
    uid = message.from_user.id
    body = (message.text or message.caption or "").strip()
    if body.lower() == "/cancel":
        await state.clear()
        await message.answer(t(lang, "complaint_cancelled"), reply_markup=user_main_menu(lang))
        return
    hour_ago = datetime.utcnow() - timedelta(hours=1)
    async with async_session() as session:
        recent = await session.scalar(select(func.count(Complaint.id)).where(
            and_(Complaint.user_id == uid, Complaint.created_at >= hour_ago))) or 0
    if recent >= COMPLAINT_HOURLY_LIMIT and uid not in ADMIN_IDS:
        await message.answer(t(lang, "complaint_limit", limit=COMPLAINT_HOURLY_LIMIT))
        return
    c = Complaint(user_id=uid, chat_id=message.chat.id, username=message.from_user.username,
                  full_name=message.from_user.full_name or "-", lang=lang, kind=_complaint_kind(message), body=body[:4000])
    async with async_session() as session:
        session.add(c)
        await session.commit()
    delivered = await _send_complaint_to_admins(message.bot, c, message)
    logger.info("shikoyat #%s saqlandi, adminlarga yetkazildi: %s/%s", c.id, delivered, len(ADMIN_IDS))
    await state.clear()
    await message.answer(t(lang, "complaint_sent", id=c.id), reply_markup=user_main_menu(lang))


async def send_lyrics(message: Message, lang: str, data: dict):
    title, artist, lyrics = data.get("title", ""), data.get("artist", ""), data.get("lyrics", "")
    if not data.get("found") or not lyrics:
        await message.answer(t(lang, "lyrics_not_found"))
        return
    text = f"🎵 <b>{html.escape(title)}</b>\n👤 {html.escape(artist)}\n\n{html.escape(lyrics)}"
    await message.answer(text[:4000], parse_mode="HTML")


@router.message(LyricsState.waiting_query, F.text)
async def lyrics_query(message: Message, state: FSMContext):
    """'Aniqlash va matn': havola -> qo'shiqni aniqlaydi; qo'shiq nomi / matn parchasi -> matnini topadi;
    matn topilmasa -> nom bo'yicha musiqa qidiradi. (Audio / ovoz / video alohida ishlaydi — media_recognize.)"""
    lang = await gate(message)
    if not lang:
        return
    await state.clear()
    uid = message.from_user.id
    query = message.text.strip()

    # 1) HAVOLA (YouTube, TikTok, Instagram...) — audio parchasidan qo'shiqni aniqlaymiz
    if is_url(query):
        url = extract_url(query)
        if not is_valid_url(url):
            await message.answer(t(lang, "err_invalid_link"))
            return
        await _recognize_link(message, uid, lang, url)
        return

    if await over_limit(uid):
        await message.answer(t(lang, "rate_limit", limit=HOURLY_LIMIT))
        return

    # 2) Nom yoki matn parchasi — qo'shiq matnini qidiramiz
    async with Wait(message, t(lang, "lyrics_loading"), ChatAction.TYPING):
        # 4+ so'z — qo'shiq matnidan parcha deb olinadi (asl qo'shiqni topadi), aks holda nom sifatida qidiriladi
        if len(query.split()) >= 4:
            data = await find_song_by_lyrics(query)
            if not (data and data.get("found") and data.get("lyrics")):
                data = await get_lyrics(query)
        else:
            data = await get_lyrics(query)
            if not (data and data.get("found")):
                data = await find_song_by_lyrics(query)
    await log_action(uid, query, "lyrics")
    if data and data.get("found") and data.get("lyrics"):
        await send_lyrics(message, lang, data)
        return

    # 3) Matn topilmadi — nom bo'yicha musiqa qidiramiz (natijadan tanlab yuklab olish mumkin)
    async with Wait(message, t(lang, "searching"), ChatAction.TYPING):
        results = await search_media(query, limit=5)
    if results:
        store[f"{uid}:results"] = results
        await message.answer(t(lang, "results_all"), parse_mode="HTML", reply_markup=search_results_kb(results))
    else:
        await message.answer(t(lang, "lyrics_not_found"))


@router.callback_query(F.data == "rec_lyr")
async def recognized_lyrics(callback: CallbackQuery):
    await callback.answer()
    lang = await get_lang(callback.from_user)
    rec = _rec_from_message(callback.message) or store.get(f"{callback.from_user.id}:rec")
    if not rec:
        await callback.message.answer(t(lang, "expired"))
        return
    async with Wait(callback.message, t(lang, "lyrics_loading"), ChatAction.TYPING):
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
        if not await _admit(message, lang):
            return
        async with Wait(message, t(lang, "getting_info"), ChatAction.TYPING):
            async with timed("havola ma'lumoti (yt-dlp)", uid):
                info = await get_video_info(url)
        if info.get("error") or not info.get("title"):
            await message.answer(t(lang, "err_info_not_received", err=info.get("error", "?")))
            return
        store[f"{uid}:link"] = url
        store[f"{uid}:info"] = info
        dur = int(info.get("duration") or 0)
        # Havola sarlavhaga YASHIRIN qo'yiladi: tugma bosilganda ma'lumot xabarning o'zidan tiklanadi (xotira yo'qolsa ham)
        title_link = f'<a href="{html.escape(url, quote=True)}">{html.escape(info["title"])}</a>'
        await message.answer(
            t(lang, "link_info", title=title_link, dur=f"{dur // 60}:{dur % 60:02d}"),
            parse_mode="HTML", reply_markup=link_actions_kb(lang),
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )
        return

    # Oddiy matn — qo'shiq nomi bo'yicha qidirish
    async with Wait(message, t(lang, "searching"), ChatAction.TYPING):
        async with timed("qidiruv (yt-dlp)", uid):
            results = await search_media(text, limit=5)
    if not results:
        await message.answer(t(lang, "not_found"))
        return
    store[f"{uid}:results"] = results
    await log_action(uid, text, "music")
    await message.answer(t(lang, "results_all"), parse_mode="HTML", reply_markup=search_results_kb(results))


def _link_and_info(callback, uid: int) -> tuple:
    """(havola, ma'lumot). Havola avval XABARDAN olinadi (aniq shu xabarniki), topilmasa — xotiradan."""
    stored = store.get(f"{uid}:link")
    url = _url_from_message(callback.message) or stored or ""
    info = (store.get(f"{uid}:info") or {}) if (url and url == stored) else {}
    return url, info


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


@router.callback_query(F.data == "dl_audio")
async def link_download(callback: CallbackQuery):
    await callback.answer()
    uid = callback.from_user.id
    lang = await get_lang(callback.from_user)
    url, info = _link_and_info(callback, uid)
    if not url:
        await callback.message.answer(t(lang, "expired"))
        return
    await deliver_audio(callback.message, uid, lang, url, int(info.get("duration") or 0), info.get("_json"))


@router.callback_query(F.data == "dl_video")
async def link_video(callback: CallbackQuery):
    await callback.answer()
    uid = callback.from_user.id
    lang = await get_lang(callback.from_user)
    url, info = _link_and_info(callback, uid)
    if not url:
        await callback.message.answer(t(lang, "expired"))
        return
    await deliver_video(callback.message, uid, lang, url, int(info.get("duration") or 0), info.get("_json"))


async def _recognize_link(message: Message, uid: int, lang: str, url: str):
    """Havoladan audio parchasini olib, qo'shiqni aniqlaydi (tugma ham, 'Aniqlash va matn' ham shuni ishlatadi)."""
    if not await _begin_job(message, uid, lang):
        return
    file_path = None
    try:
        async with Wait(message, t(lang, "recognizing"), ChatAction.TYPING):
            file_path, err = await download_audio_snippet(url, seconds=60)
            if not file_path:
                await message.answer(t(lang, "ffmpeg_missing") if _is_ffmpeg_error(err) else f"❌ {err}")
                return
            async with timed("musiqa aniqlash (havola)", uid):
                result = await recognize_music(file_path)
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
        if file_path:
            _rm_tmp(file_path)


@router.callback_query(F.data == "dl_recog")
async def link_recognize(callback: CallbackQuery):
    await callback.answer()
    uid = callback.from_user.id
    lang = await get_lang(callback.from_user)
    url, _info = _link_and_info(callback, uid)
    if not url:
        await callback.message.answer(t(lang, "expired"))
        return
    await _recognize_link(callback.message, uid, lang, url)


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
