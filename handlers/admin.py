import asyncio
import hmac
import html
import logging
import time
from datetime import datetime, timedelta

from aiogram import Router, F
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy import select, func

from config import ADMIN_IDS, ADMIN_PASSWORD
from database import async_session, User, SearchLog, Complaint
from locales.texts import t
from keyboards.buttons import (
    admin_menu_kb, admin_update_kb, admin_back_kb, admin_bcast_confirm_kb, admin_bcast_stop_kb, admin_wmedia_kb,
)
from utils.diag import run_diagnostics
from utils.wait import add_wait_media, clear_wait_media, get_wait_media, invalidate as wait_invalidate
from utils.downloader import self_update_ytdlp, get_versions, provider_status

router = Router()
logger = logging.getLogger(__name__)

SESSION_TIMEOUT = 3600   # parol kiritgan admin sessiyasi — 1 soat
MAX_PASSWORD_ATTEMPTS = 3
_sessions: dict = {}     # {user_id: kirgan vaqti}
_attempts: dict = {}     # {user_id: noto'g'ri urinishlar}


class AdminAuth(StatesGroup):
    waiting_password = State()


def is_admin(uid: int) -> bool:
    return uid in ADMIN_IDS


def is_authed(uid: int) -> bool:
    ts = _sessions.get(uid)
    if ts is None:
        return False
    if time.time() - ts > SESSION_TIMEOUT:
        _sessions.pop(uid, None)
        return False
    return True


async def _guard(callback: CallbackQuery) -> bool:
    """Admin tugmalari faqat ro'yxatdagi va parol kiritgan adminlar uchun."""
    uid = callback.from_user.id
    if not is_admin(uid) or not is_authed(uid):
        await callback.answer("🔐 Avval /admin orqali kiring!", show_alert=True)
        return False
    return True


async def _edit(callback: CallbackQuery, text: str, kb):
    try:
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
    except Exception:
        await callback.message.answer(text, parse_mode="HTML", reply_markup=kb)


# ==================== KIRISH ====================

@router.message(Command("myid"))
async def my_id(message: Message):
    await message.answer(f"🆔 Sizning Telegram ID: <code>{message.from_user.id}</code>", parse_mode="HTML")


@router.message(Command("admin"))
async def admin_panel(message: Message, state: FSMContext):
    uid = message.from_user.id
    if not is_admin(uid):
        logger.warning("/admin rad etildi: id=%s ADMIN_IDS ro'yxatida yo'q. /myid bilan ID'ni tekshiring.", uid)
        return
    if not ADMIN_PASSWORD:
        await message.answer("⚠️ <b>ADMIN_PASSWORD sozlanmagan.</b>\nMuhit o'zgaruvchisiga ADMIN_PASSWORD qo'shing va botni qayta ishga tushiring.",
                             parse_mode="HTML")
        return
    if is_authed(uid):
        await state.clear()
        await message.answer("👨‍💼 <b>Admin panel</b>", parse_mode="HTML", reply_markup=admin_menu_kb())
        return
    _attempts[uid] = 0
    await state.set_state(AdminAuth.waiting_password)
    await message.answer("🔐 <b>Admin panel</b>\n\nParolni kiriting:", parse_mode="HTML")


@router.message(AdminAuth.waiting_password, F.text)
async def check_password(message: Message, state: FSMContext):
    uid = message.from_user.id
    if not is_admin(uid):
        return
    try:
        await message.delete()  # parol chatda qolmasin
    except Exception:
        pass
    if hmac.compare_digest((message.text or "").strip().encode(), ADMIN_PASSWORD.strip().encode()):
        _sessions[uid] = time.time()
        _attempts.pop(uid, None)
        await state.clear()
        await message.answer("✅ <b>Xush kelibsiz!</b>\n\n👨‍💼 Admin panel", parse_mode="HTML", reply_markup=admin_menu_kb())
        return
    _attempts[uid] = _attempts.get(uid, 0) + 1
    left = MAX_PASSWORD_ATTEMPTS - _attempts[uid]
    if left <= 0:
        _attempts.pop(uid, None)
        await state.clear()
        await message.answer("⛔ 3 marta noto'g'ri parol kiritdingiz. /admin orqali qaytadan urinib ko'ring.")
    else:
        await message.answer(f"❌ Parol noto'g'ri! Qolgan urinishlar: {left}")


@router.callback_query(F.data == "adm_back")
async def admin_back(callback: CallbackQuery):
    if not await _guard(callback):
        return
    await _edit(callback, "👨‍💼 <b>Admin panel</b>", admin_menu_kb())
    await callback.answer()


# ==================== STATISTIKA: jami va faol userlar ====================

async def build_stats() -> str:
    now = datetime.utcnow()
    d1, d7, d30 = now - timedelta(days=1), now - timedelta(days=7), now - timedelta(days=30)
    async with async_session() as session:
        total = await session.scalar(select(func.count(User.id))) or 0

        async def new_since(dt):
            return await session.scalar(select(func.count(User.id)).where(User.created_at >= dt)) or 0

        async def active_since(dt):
            return await session.scalar(
                select(func.count(func.distinct(SearchLog.user_id))).where(SearchLog.created_at >= dt)
            ) or 0

        new1, new7, new30 = await new_since(d1), await new_since(d7), await new_since(d30)
        act1, act7, act30 = await active_since(d1), await active_since(d7), await active_since(d30)
        actions30 = await session.scalar(select(func.count(SearchLog.id)).where(SearchLog.created_at >= d30)) or 0
        by_lang = (await session.execute(select(User.lang, func.count(User.id)).group_by(User.lang)
                                         .order_by(func.count(User.id).desc()))).all()

    langs = ", ".join(f"{html.escape(str(lg))}: {n}" for lg, n in by_lang) or "-"
    return (
        "📊 <b>Statistika</b>\n\n"
        f"👤 <b>Jami foydalanuvchilar: {total}</b>\n\n"
        "🟢 <b>Faol foydalanuvchilar</b> (qidirgan / yuklagan / aniqlatgan)\n"
        f"• so'nggi 24 soat: <b>{act1}</b>\n"
        f"• so'nggi 7 kun: <b>{act7}</b>\n"
        f"• so'nggi 30 kun: <b>{act30}</b>\n\n"
        "🆕 <b>Yangi foydalanuvchilar</b>\n"
        f"• 24 soat: <b>{new1}</b> • 7 kun: <b>{new7}</b> • 30 kun: <b>{new30}</b>\n\n"
        f"📥 So'nggi 30 kunda so'rovlar: <b>{actions30}</b>\n"
        f"🌐 Tillar: {langs}\n\n"
        f"<i>Vaqt: {now:%Y-%m-%d %H:%M} UTC</i>"
    )


@router.callback_query(F.data == "adm_stats")
async def admin_stats(callback: CallbackQuery):
    if not await _guard(callback):
        return
    try:
        text = await build_stats()
    except Exception as e:
        logger.exception("statistika xatosi")
        text = f"❌ Statistikani olib bo'lmadi: {html.escape(str(e)[:200])}"
    await _edit(callback, text, admin_back_kb("adm_stats"))
    await callback.answer()


# ==================== KUTUBXONALARNI YANGILASH ====================

def _versions_text() -> str:
    v = get_versions()
    providers = []
    for name, mins in provider_status():
        providers.append(f"{'🟢' if not mins else '🔴'} {name}" + (f" ({mins} daq. o'chiq)" if mins else ""))
    return (
        "🔄 <b>Kutubxonalarni yangilash</b>\n\n"
        f"⬇️ yt-dlp (yuklash): <code>{v.get('yt-dlp') or '—'}</code>\n"
        f"🎤 shazamio (musiqa aniqlash): <code>{v.get('shazamio') or '—'}</code>\n"
        f"🤖 aiogram: <code>{v.get('aiogram') or '—'}</code>\n\n"
        f"🎵 Aniqlash xizmatlari: {' • '.join(providers) or '—'}\n\n"
        "Yuklash yoki aniqlash buzilsa (YouTube/TikTok o'zgargan bo'lsa) — yangilang. "
        "Qayta ishga tushirish shart emas. Yangilangach sinov o'tkaziladi, sinovdan o'tmasa avvalgi versiyaga qaytariladi."
    )


@router.callback_query(F.data == "adm_update")
async def admin_update_menu(callback: CallbackQuery):
    if not await _guard(callback):
        return
    await _edit(callback, _versions_text(), admin_update_kb())
    await callback.answer()


async def _run_update(callback: CallbackQuery, ytdlp: bool, shazam: bool):
    if not await _guard(callback):
        return
    await callback.answer("⏳ Yangilanmoqda...")
    what = " + ".join(x for x, f in (("yt-dlp", ytdlp), ("shazamio", shazam)) if f)
    await _edit(callback, f"⏳ <b>{what}</b> yangilanmoqda...\n\n1–2 daqiqa ketishi mumkin, kuting.", None)
    ok, result = await self_update_ytdlp(ytdlp=ytdlp, shazam=shazam)
    head = ("✅ " if ok else "❌ ") + html.escape(result)
    await _edit(callback, f"{head}\n\n{_versions_text()}", admin_update_kb())


@router.callback_query(F.data == "adm_upd_all")
async def upd_all(callback: CallbackQuery):
    await _run_update(callback, True, True)


@router.callback_query(F.data == "adm_upd_ytdlp")
async def upd_ytdlp(callback: CallbackQuery):
    await _run_update(callback, True, False)


@router.callback_query(F.data == "adm_upd_shazam")
async def upd_shazam(callback: CallbackQuery):
    await _run_update(callback, False, True)


@router.message(Command("update"))
async def update_cmd(message: Message):
    """Tezkor buyruq: /update — hammasini yangilaydi (faqat parol kiritgan admin)."""
    uid = message.from_user.id
    if not is_admin(uid) or not is_authed(uid):
        return
    msg = await message.answer("⏳ yt-dlp va shazamio yangilanmoqda...")
    ok, result = await self_update_ytdlp()
    await msg.edit_text(("✅ " if ok else "❌ ") + html.escape(result))


# ==================== HAMMAGA XABAR YUBORISH (REKLAMA) ====================
# Faqat admin. Xabar copy_message orqali yuboriladi: matn, rasm, video, audio, fayl, GIF — formati va izohi (caption) saqlanadi,
# "forwarded from" yozuvi chiqmaydi. Telegram limiti (~30 xabar/soniya) buzilmasligi uchun sekin (~20/s) yuboriladi.

class Broadcast(StatesGroup):
    waiting_message = State()


SEND_DELAY = 0.05                       # xabarlar orasidagi pauza (soniya)
_bcast = {"running": False, "stop": False, "task": None}


async def _send_one(bot, uid: int, src_chat: int, src_msg: int) -> str:
    """Bitta foydalanuvchiga yuboradi. Qaytaradi: ok / blocked / failed."""
    for _ in range(3):
        try:
            await bot.copy_message(chat_id=uid, from_chat_id=src_chat, message_id=src_msg)
            return "ok"
        except TelegramRetryAfter as e:           # Telegram "sekinroq" desa — kutib, qayta urinamiz
            await asyncio.sleep(e.retry_after + 1)
        except TelegramForbiddenError:            # foydalanuvchi botni bloklagan / chatni o'chirgan
            return "blocked"
        except TelegramBadRequest:                # chat topilmadi va h.k.
            return "failed"
        except Exception as e:                    # tarmoq uzilishi — qisqa kutib qayta urinamiz
            logger.warning("broadcast: %s -> %s", uid, type(e).__name__)
            await asyncio.sleep(2)
    return "failed"


async def _run_broadcast(bot, admin_chat: int, prog_chat: int, prog_msg: int, src_chat: int, src_msg: int):
    _bcast.update(running=True, stop=False)
    sent = blocked = failed = 0
    started = time.time()
    total = 0
    try:
        async with async_session() as session:
            ids = (await session.execute(select(User.id))).scalars().all()
        total = len(ids)
        last_edit = 0.0
        for uid in ids:
            if _bcast["stop"]:
                break
            res = await _send_one(bot, uid, src_chat, src_msg)
            if res == "ok":
                sent += 1
            elif res == "blocked":
                blocked += 1
            else:
                failed += 1
            if time.time() - last_edit > 3:
                last_edit = time.time()
                try:
                    await bot.edit_message_text(
                        f"📤 <b>Yuborilmoqda...</b>\n\n✅ {sent}  🚫 {blocked}  ⚠️ {failed}  /  {total}",
                        chat_id=prog_chat, message_id=prog_msg, parse_mode="HTML", reply_markup=admin_bcast_stop_kb(),
                    )
                except Exception:
                    pass
            await asyncio.sleep(SEND_DELAY)
        done = sent + blocked + failed
        stopped = _bcast["stop"] and done < total
        text = (
            ("⛔ <b>To'xtatildi</b>" if stopped else "✅ <b>Yuborish tugadi</b>") + "\n\n"
            f"👥 Jami: <b>{total}</b>" + (f" (qayta ishlandi: {done})" if stopped else "") + "\n"
            f"✅ Yetkazildi: <b>{sent}</b>\n"
            f"🚫 Botni bloklaganlar: <b>{blocked}</b>\n"
            f"⚠️ Xato: <b>{failed}</b>\n"
            f"⏱ Vaqt: {int(time.time() - started)} s"
        )
        logger.info("Broadcast: jami=%s ok=%s blocked=%s failed=%s stopped=%s", total, sent, blocked, failed, stopped)
        await bot.send_message(admin_chat, text, parse_mode="HTML", reply_markup=admin_back_kb())
    except Exception as e:  # noqa: BLE001
        logger.exception("broadcast xatosi")
        try:
            await bot.send_message(admin_chat, f"❌ Yuborishda xatolik: {html.escape(str(e)[:200])}\n"
                                               f"Yuborildi: {sent}, bloklagan: {blocked}, xato: {failed}")
        except Exception:
            pass
    finally:
        _bcast["running"] = False


@router.callback_query(F.data == "adm_bcast")
async def bcast_start(callback: CallbackQuery, state: FSMContext):
    if not await _guard(callback):
        return
    if _bcast["running"]:
        await callback.answer("⏳ Hozir xabar yuborilmoqda. Tugashini kuting.", show_alert=True)
        return
    await state.set_state(Broadcast.waiting_message)
    await _edit(
        callback,
        "📢 <b>Hammaga xabar yuborish</b>\n\n"
        "Yuboriladigan xabarni <b>shu chatga yuboring</b>: matn, rasm, video, audio, fayl yoki GIF "
        "(izoh va formatlash saqlanadi). Faqat <b>bitta</b> xabar yuboring.\n\n"
        "Bekor qilish uchun /cancel yozing.",
        admin_back_kb(),
    )
    await callback.answer()


@router.message(Broadcast.waiting_message)
async def bcast_receive(message: Message, state: FSMContext):
    uid = message.from_user.id
    if not is_admin(uid) or not is_authed(uid):
        await state.clear()
        return
    if (message.text or "").strip().lower() == "/cancel":
        await state.clear()
        await message.answer("❌ Bekor qilindi.", reply_markup=admin_menu_kb())
        return
    async with async_session() as session:
        total = await session.scalar(select(func.count(User.id))) or 0
    await state.update_data(src_chat=message.chat.id, src_msg=message.message_id)
    await message.reply(
        f"📢 Shu xabar <b>{total}</b> ta foydalanuvchiga yuboriladi.\n\nTasdiqlaysizmi?",
        parse_mode="HTML", reply_markup=admin_bcast_confirm_kb(total),
    )


@router.callback_query(F.data == "bc_cancel")
async def bcast_cancel(callback: CallbackQuery, state: FSMContext):
    if not await _guard(callback):
        return
    await state.clear()
    await _edit(callback, "❌ Bekor qilindi.\n\n👨‍💼 <b>Admin panel</b>", admin_menu_kb())
    await callback.answer()


@router.callback_query(F.data == "bc_go")
async def bcast_go(callback: CallbackQuery, state: FSMContext):
    if not await _guard(callback):
        return
    if _bcast["running"]:
        await callback.answer("⏳ Yuborish allaqachon ketmoqda.", show_alert=True)
        return
    data = await state.get_data()
    src_chat, src_msg = data.get("src_chat"), data.get("src_msg")
    if not src_chat or not src_msg:
        await callback.answer("❌ Xabar topilmadi. Qaytadan boshlang.", show_alert=True)
        return
    await state.clear()
    _bcast["running"] = True            # bir vaqtda faqat bitta yuborish
    await _edit(callback, "⏳ <b>Yuborish boshlandi...</b>", admin_bcast_stop_kb())
    await callback.answer()
    _bcast["task"] = asyncio.create_task(_run_broadcast(
        callback.bot, callback.from_user.id, callback.message.chat.id, callback.message.message_id, src_chat, src_msg,
    ))


@router.callback_query(F.data == "bc_stop")
async def bcast_stop(callback: CallbackQuery):
    if not await _guard(callback):
        return
    _bcast["stop"] = True
    await callback.answer("⛔ To'xtatilmoqda...")


# ==================== DIAGNOSTIKA ====================
_diag = {"running": False}


@router.callback_query(F.data == "adm_diag")
async def admin_diag(callback: CallbackQuery):
    """Serverning o'zida: protsessor tezligi, baza, YouTube, matn xizmatlari va Shazam qancha vaqt olishini o'lchaydi."""
    if not await _guard(callback):
        return
    if _diag["running"]:
        await callback.answer("⏳ Diagnostika allaqachon ketmoqda, kuting.", show_alert=True)
        return
    _diag["running"] = True
    await callback.answer("⏳ Tekshirilmoqda...")
    await _edit(callback, "🩺 <b>Diagnostika boshlandi...</b>\n\nBu 1–3 daqiqa olishi mumkin, kuting.", None)
    try:
        text_out = await run_diagnostics()
    except Exception as e:  # noqa: BLE001
        logger.exception("diagnostika xatosi")
        text_out = f"❌ Diagnostika xatosi: {html.escape(str(e)[:200])}"
    finally:
        _diag["running"] = False
    await _edit(callback, text_out[:4000], admin_back_kb("adm_diag"))


# ==================== KUTISH STIKERI / GIF ====================
# Og'ir ish uzoq kutilganda (6 soniyadan ko'p) foydalanuvchiga shu stiker yoki GIF ko'rsatiladi, ish tugagach o'chiriladi.

class WaitMediaState(StatesGroup):
    waiting = State()


@router.callback_query(F.data == "adm_wmedia")
async def wmedia_start(callback: CallbackQuery, state: FSMContext):
    if not await _guard(callback):
        return
    wait_invalidate()
    n = len(await get_wait_media())
    await state.set_state(WaitMediaState.waiting)
    await _edit(
        callback,
        "🎞 <b>Kutish stikeri / GIF</b>\n\n"
        f"Hozir saqlangan: <b>{n}</b> ta.\n\n"
        "Shu chatga <b>stiker</b> yoki <b>GIF</b> yuboring — u kutish paytida foydalanuvchilarga ko'rsatiladi. "
        "Bir nechtasini yuborsangiz, tasodifiy biri tanlanadi. "
        "Stiker/GIF qo'shilmasa, faqat jonli matn ko'rsatkichi chiqadi.\n\n"
        "Tugatish uchun /cancel yozing.",
        admin_wmedia_kb(),
    )
    await callback.answer()


@router.message(WaitMediaState.waiting)
async def wmedia_receive(message: Message, state: FSMContext):
    uid = message.from_user.id
    if not is_admin(uid) or not is_authed(uid):
        await state.clear()
        return
    if (message.text or "").strip().lower() == "/cancel":
        await state.clear()
        await message.answer("✅ Tayyor.", reply_markup=admin_menu_kb())
        return
    if message.sticker:
        kind, file_id = "sticker", message.sticker.file_id
    elif message.animation:
        kind, file_id = "animation", message.animation.file_id
    else:
        await message.answer("⚠️ Faqat stiker yoki GIF yuboring (yoki /cancel).")
        return
    total = await add_wait_media(kind, file_id)
    await message.answer(f"✅ Qo'shildi ({'stiker' if kind == 'sticker' else 'GIF'}). Jami: <b>{total}</b> ta.\n"
                         "Yana yuborishingiz yoki /cancel yozishingiz mumkin.", parse_mode="HTML")


@router.callback_query(F.data == "wm_clear")
async def wmedia_clear(callback: CallbackQuery, state: FSMContext):
    if not await _guard(callback):
        return
    n = await clear_wait_media()
    await state.clear()
    await _edit(callback, f"🗑 O'chirildi: {n} ta.\n\n👨‍💼 <b>Admin panel</b>", admin_menu_kb())
    await callback.answer()


# ==================== SHIKOYATLAR ====================
# Foydalanuvchi shikoyatlari barcha adminlarga to'liq keladi. Bu yerda: javob berish, yopish va ro'yxat.
# Tugmalar faqat ADMIN_IDS dagilar uchun ishlaydi (parol sessiyasi shart emas — xabar zaten faqat adminlarga yuborilgan).

class ComplaintReply(StatesGroup):
    waiting = State()


def _cmp_id(data: str) -> int:
    return int(data.rsplit("_", 1)[1])


@router.callback_query(F.data.startswith("cmp_reply_"))
async def cmp_reply_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("🔐 Ruxsat yo'q", show_alert=True)
        return
    cid = _cmp_id(callback.data)
    async with async_session() as session:
        c = await session.get(Complaint, cid)
    if not c:
        await callback.answer("Shikoyat topilmadi", show_alert=True)
        return
    await state.set_state(ComplaintReply.waiting)
    await state.update_data(cid=cid)
    await callback.message.answer(
        f"✉️ <b>#{cid}</b> shikoyatiga javobingizni yuboring (matn yoki rasm/video/ovoz).\nBekor qilish: /cancel",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(ComplaintReply.waiting)
async def cmp_reply_send(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if (message.text or "").strip().lower() == "/cancel":
        await state.clear()
        await message.answer("❌ Javob bekor qilindi.")
        return
    cid = (await state.get_data()).get("cid")
    async with async_session() as session:
        c = await session.get(Complaint, cid) if cid else None
    if not c:
        await state.clear()
        await message.answer("⚠️ Shikoyat topilmadi.")
        return
    try:
        if message.text:
            await message.bot.send_message(c.chat_id, t(c.lang, "complaint_reply", id=cid, text=html.escape(message.text)),
                                           parse_mode="HTML")
        else:   # media: avval sarlavha, keyin asl xabar nusxasi (izoh ham saqlanadi)
            await message.bot.send_message(c.chat_id, t(c.lang, "complaint_reply", id=cid, text="⬇️"), parse_mode="HTML")
            await message.bot.copy_message(c.chat_id, message.chat.id, message.message_id)
    except TelegramForbiddenError:
        await message.answer("⚠️ Foydalanuvchi botni bloklagan — javob yetib bormadi.")
        await state.clear()
        return
    except Exception as e:  # noqa: BLE001
        logger.warning("shikoyatga javob yuborilmadi: %s", e)
        await message.answer(f"⚠️ Javob yuborilmadi: {html.escape(str(e)[:150])}")
        return
    async with async_session() as session:
        c = await session.get(Complaint, cid)
        c.status, c.answered_at, c.answered_by = "answered", datetime.utcnow(), message.from_user.id
        await session.commit()
    await state.clear()
    await message.answer(f"✅ Javob #{cid} foydalanuvchiga yuborildi.")


@router.callback_query(F.data.startswith("cmp_close_"))
async def cmp_close(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("🔐 Ruxsat yo'q", show_alert=True)
        return
    cid = _cmp_id(callback.data)
    async with async_session() as session:
        c = await session.get(Complaint, cid)
        if c and c.status != "answered":
            c.status = "closed"
            await session.commit()
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await callback.message.answer(f"✅ Shikoyat #{cid} yopildi.")
    await callback.answer()


@router.callback_query(F.data == "adm_cmp")
async def admin_complaints(callback: CallbackQuery):
    if not await _guard(callback):
        return
    async with async_session() as session:
        counts = dict((await session.execute(select(Complaint.status, func.count(Complaint.id)).group_by(Complaint.status))).all())
        newest = (await session.execute(
            select(Complaint).where(Complaint.status == "new").order_by(Complaint.id.desc()).limit(10)
        )).scalars().all()
    rows = [[InlineKeyboardButton(
        text=f"✉️ #{c.id} {c.full_name[:14]}: {(c.body or c.kind)[:22]}", callback_data=f"cmp_reply_{c.id}")] for c in newest]
    rows.append([InlineKeyboardButton(text="🔙 Orqaga", callback_data="adm_back")])
    await _edit(
        callback,
        "📬 <b>Shikoyatlar</b>\n\n"
        f"🆕 Javobsiz: <b>{counts.get('new', 0)}</b>   ✅ Javob berilgan: {counts.get('answered', 0)}   🗂 Yopilgan: {counts.get('closed', 0)}\n\n"
        + ("Javobsiz shikoyatlar (so'nggi 10 ta) — bosib javob bering:" if newest else "Javobsiz shikoyat yo'q 🎉"),
        InlineKeyboardMarkup(inline_keyboard=rows),
    )
    await callback.answer()
