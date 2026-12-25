"""Global xato ushlagich: kutilmagan xato bo'lsa bot jim qolmaydi — foydalanuvchiga xabar beradi va xatoni logga yozadi."""
import logging

from aiogram import Bot
from aiogram.types import ErrorEvent

from handlers.user import lang_cache
from locales.texts import t

logger = logging.getLogger(__name__)


async def on_error(event: ErrorEvent, bot: Bot) -> bool:
    logger.error("Ushlanmagan xato: %s: %s", type(event.exception).__name__, event.exception, exc_info=event.exception)
    upd = event.update
    chat_id = uid = None
    try:
        if upd.message:
            chat_id, uid = upd.message.chat.id, upd.message.from_user.id
        elif upd.callback_query:
            uid = upd.callback_query.from_user.id
            chat_id = upd.callback_query.message.chat.id if upd.callback_query.message else uid
        if chat_id:
            await bot.send_message(chat_id, t(lang_cache.get(uid) or "uz", "generic_error"))
    except Exception:  # noqa: BLE001 — xabar yuborib bo'lmasa ham bot ishlashda davom etadi
        pass
    return True
