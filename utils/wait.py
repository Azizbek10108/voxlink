"""
Kutish paytidagi jonli ko'rsatkich.

Og'ir ish (yuklash, aniqlash...) bajarilayotganda foydalanuvchi "bot qotib qoldimi?" deb o'ylamasligi uchun:
  • progress xabari har ~4 soniyada yangilanadi: aylanuvchi emoji + o'tgan soniyalar
  • chat tepasida doimiy "yuklanmoqda..." holati (Telegram buni 5 soniyadan keyin o'chiradi — shuning uchun takrorlanadi)
  • kutish uzoqqa cho'zilsa (>MEDIA_AFTER soniya) va admin GIF qo'shgan bo'lsa — xabar GIF'ga almashadi va
    progress MATNI shu GIF'ning izohi (caption) bo'lib qoladi: GIF ham, matn ham BITTA xabarda ko'rinadi.
    (Stiker izoh qabul qilmaydi — faqat stiker qo'shilgan bo'lsa u matn xabari yonida alohida chiqadi.)
  • ko'p foydalanuvchi bir vaqtda kutsa, yangilash oralig'i avtomatik cho'ziladi (Telegram limiti ~30 so'rov/s)
Ish tugagach hammasi (progress xabari, GIF, stiker) o'chiriladi.
"""
import asyncio
import logging
import os
import random
import time

from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramRetryAfter
from sqlalchemy import select, delete

from database import async_session, WaitMedia

logger = logging.getLogger(__name__)

WAIT_TICK = float(os.environ.get("WAIT_TICK", "4"))          # progress yangilanish oralig'i (soniya)
MEDIA_AFTER = float(os.environ.get("WAIT_MEDIA_AFTER", "3"))  # shundan uzoq kutilsa GIF/stiker ko'rsatiladi
_active_waits = 0                                              # hozir nechta foydalanuvchi kutmoqda (yangilash tezligini moslash uchun)
FRAMES = ["🎵", "🎶", "🎧", "🎼"]


class _Chat:
    def __init__(self, chat_id: int):
        self.id = chat_id


class Target:
    """
    Asl Message bo'lmaganda (masalan server qayta ishga tushgandan keyin ishni tiklashda) javob yuborish uchun:
    faqat bot va chat_id bilan Message'ga o'xshash answer* usullarini beradi.
    """

    def __init__(self, bot, chat_id: int):
        self.bot = bot
        self.chat = _Chat(chat_id)

    async def answer(self, text, **kw):
        return await self.bot.send_message(self.chat.id, text, **kw)

    async def answer_audio(self, audio, **kw):
        return await self.bot.send_audio(self.chat.id, audio, **kw)

    async def answer_video(self, video, **kw):
        return await self.bot.send_video(self.chat.id, video, **kw)

    async def answer_photo(self, photo, **kw):
        return await self.bot.send_photo(self.chat.id, photo, **kw)


# ---------------- kutish stiker/GIF lari (admin qo'shadi) ----------------
_cache = {"ts": None, "items": []}   # ts=None — hali o'qilmagan (time.monotonic() yangi serverda kichik bo'lishi mumkin, 0.0 bilan taqqoslab bo'lmaydi)


async def get_wait_media() -> list:
    """[(kind, file_id)] — 60 soniya keshlanadi (har so'rovda bazaga bormaslik uchun)."""
    now = time.monotonic()
    if _cache["ts"] is not None and now - _cache["ts"] < 60:
        return _cache["items"]
    try:
        async with async_session() as s:
            rows = (await s.execute(select(WaitMedia.kind, WaitMedia.file_id))).all()
        _cache["items"] = [(k, f) for k, f in rows]
        _cache["ts"] = now
    except Exception as e:  # noqa: BLE001
        logger.warning("wait_media o'qilmadi: %s", e)
    return _cache["items"]


def invalidate() -> None:
    _cache["ts"] = None


async def add_wait_media(kind: str, file_id: str) -> int:
    """Qo'shadi va jami sonini qaytaradi."""
    async with async_session() as s:
        exists = (await s.execute(select(WaitMedia.id).where(WaitMedia.file_id == file_id))).first()
        if not exists:
            s.add(WaitMedia(kind=kind, file_id=file_id))
            await s.commit()
        total = len((await s.execute(select(WaitMedia.id))).all())
    invalidate()
    return total


async def clear_wait_media() -> int:
    async with async_session() as s:
        n = len((await s.execute(select(WaitMedia.id))).all())
        await s.execute(delete(WaitMedia))
        await s.commit()
    invalidate()
    return n


async def _send_media(target):
    items = await get_wait_media()
    if not items:
        return None
    kind, file_id = random.choice(items)
    try:
        if kind == "sticker":
            return await target.bot.send_sticker(target.chat.id, file_id)
        return await target.bot.send_animation(target.chat.id, file_id)
    except Exception as e:  # noqa: BLE001
        logger.warning("kutish stikeri yuborilmadi (file_id yaroqsiz bo'lishi mumkin): %s", str(e)[:100])
        return None


# ---------------- jonli kutish ko'rsatkichi ----------------
def _queue_note() -> str:
    """Bot band bo'lsa — foydalanuvchi 'qotib qoldimi?' deb o'ylamasligi uchun qisqa izoh."""
    try:
        from utils.downloader import queue_waiting
        n = queue_waiting()
        return f"\n🚦 Navbatda: {n}" if n > 0 else ""
    except Exception:  # noqa: BLE001
        return ""


class Wait:
    """
    async with Wait(target, "⏳ Yuklanmoqda...", ChatAction.UPLOAD_DOCUMENT) as w:
        ...                      # og'ir ish
        w.set("📤 Yuborilmoqda...")   # bosqich o'zgarganda matnni almashtirish
    """

    def __init__(self, target, text: str, action=ChatAction.TYPING):
        self.target = target
        self.stage = text
        self.action = action
        self.msg = None          # progress xabari (matn yoki GIF+izoh)
        self.msg_is_gif = False  # True bo'lsa matn caption sifatida yangilanadi
        self.media = None        # alohida stiker (faqat stiker qo'shilgan bo'lsa)
        self.media_done = False
        self.task = None
        self.t0 = 0.0

    def set(self, text: str, action=None) -> None:
        self.stage = text
        if action is not None:
            self.action = action

    def _text(self, i: int, elapsed: float) -> str:
        return f"{self.stage} {FRAMES[i % len(FRAMES)]}  {int(elapsed)} s{_queue_note()}"

    async def __aenter__(self):
        global _active_waits
        _active_waits += 1
        self.t0 = time.monotonic()
        try:
            self.msg = await self.target.answer(f"{self.stage} {FRAMES[0]}")
        except Exception as e:  # noqa: BLE001
            logger.warning("progress xabari yuborilmadi: %s", e)
        try:
            await self.target.bot.send_chat_action(self.target.chat.id, self.action)
        except Exception:
            pass
        self.task = asyncio.create_task(self._loop())
        return self

    async def _show_media(self, i: int, elapsed: float) -> None:
        """Uzoq kutilganda: GIF bo'lsa — matn xabarini GIF + izoh (caption) ga almashtiradi; bo'lmasa stiker."""
        bot, chat_id = self.target.bot, self.target.chat.id
        items = await get_wait_media()
        gifs = [f for k, f in items if k == "animation"]
        if gifs:
            try:
                new = await bot.send_animation(chat_id, random.choice(gifs), caption=self._text(i, elapsed))
            except Exception as e:  # noqa: BLE001
                logger.warning("kutish GIF'i yuborilmadi (file_id yaroqsiz bo'lishi mumkin): %s", str(e)[:100])
                new = None
            if new is not None:
                old, self.msg, self.msg_is_gif = self.msg, new, True
                if old:                       # eski faqat-matn xabarini olib tashlaymiz — endi matn GIF ostida
                    try:
                        await bot.delete_message(chat_id, old.message_id)
                    except Exception:
                        pass
                return
        if any(k == "sticker" for k, _ in items):
            self.media = await _send_media(self.target) or None

    async def _loop(self):
        bot, chat_id = self.target.bot, self.target.chat.id
        i = 0
        try:
            while True:
                # ko'p kutayotgan bo'lsa — kamroq yangilaymiz (har yangilash = 2 ta Telegram so'rovi; limit ~30/s)
                await asyncio.sleep(max(WAIT_TICK, _active_waits / 8.0))
                i += 1
                elapsed = time.monotonic() - self.t0
                try:
                    await bot.send_chat_action(chat_id, self.action)
                except Exception:
                    pass
                if not self.media_done and elapsed >= MEDIA_AFTER:
                    self.media_done = True
                    await self._show_media(i, elapsed)
                if self.msg is not None:
                    try:
                        if self.msg_is_gif:
                            await bot.edit_message_caption(
                                chat_id=chat_id, message_id=self.msg.message_id, caption=self._text(i, elapsed))
                        else:
                            await bot.edit_message_text(
                                self._text(i, elapsed), chat_id=chat_id, message_id=self.msg.message_id)
                    except TelegramRetryAfter as e:
                        await asyncio.sleep(min(e.retry_after, 10))
                    except Exception:
                        pass          # "message is not modified" va h.k. — e'tiborsiz
        except asyncio.CancelledError:
            pass

    async def __aexit__(self, exc_type, exc, tb):
        global _active_waits
        _active_waits = max(0, _active_waits - 1)
        if self.task:
            self.task.cancel()
            # gather(return_exceptions=True): task hali boshlanmagan bo'lsa ham CancelledError "natija" bo'lib qaytadi,
            # tashqi bekor qilish esa baribir to'g'ri tarqaladi
            await asyncio.gather(self.task, return_exceptions=True)
        for m in (self.msg, self.media):
            if m:
                try:
                    # bot.delete_message — xabar botga bog'langan-bog'lanmaganidan qat'i nazar ishlaydi
                    await self.target.bot.delete_message(self.target.chat.id, m.message_id)
                except Exception:
                    pass
        return False
