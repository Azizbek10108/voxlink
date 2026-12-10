"""
Kutish paytidagi jonli ko'rsatkich.

Og'ir ish (yuklash, aniqlash...) bajarilayotganda foydalanuvchi "bot qotib qoldimi?" deb o'ylamasligi uchun:
  • progress xabari har ~4 soniyada yangilanadi: aylanuvchi emoji + o'tgan soniyalar
  • chat tepasida doimiy "yuklanmoqda..." holati (Telegram buni 5 soniyadan keyin o'chiradi — shuning uchun takrorlanadi)
  • kutish uzoqqa cho'zilsa (>MEDIA_AFTER soniya) va admin stiker/GIF qo'shgan bo'lsa — shu ko'rsatiladi
Ish tugagach hammasi (progress xabari, stiker) o'chiriladi.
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
MEDIA_AFTER = float(os.environ.get("WAIT_MEDIA_AFTER", "6"))  # shundan uzoq kutilsa stiker/GIF ko'rsatiladi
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
        self.msg = None
        self.media = None
        self.task = None
        self.t0 = 0.0

    def set(self, text: str, action=None) -> None:
        self.stage = text
        if action is not None:
            self.action = action

    async def __aenter__(self):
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

    async def _loop(self):
        bot, chat_id = self.target.bot, self.target.chat.id
        i = 0
        try:
            while True:
                await asyncio.sleep(WAIT_TICK)
                i += 1
                elapsed = time.monotonic() - self.t0
                try:
                    await bot.send_chat_action(chat_id, self.action)
                except Exception:
                    pass
                if self.msg is not None:
                    try:
                        await bot.edit_message_text(
                            f"{self.stage} {FRAMES[i % len(FRAMES)]}  {int(elapsed)} s",
                            chat_id=chat_id, message_id=self.msg.message_id,
                        )
                    except TelegramRetryAfter as e:
                        await asyncio.sleep(min(e.retry_after, 10))
                    except Exception:
                        pass          # "message is not modified" va h.k. — e'tiborsiz
                if self.media is None and elapsed >= MEDIA_AFTER:
                    self.media = await _send_media(self.target) or False
        except asyncio.CancelledError:
            pass

    async def __aexit__(self, exc_type, exc, tb):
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
