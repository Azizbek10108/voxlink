import time
from typing import Any, Callable, Dict, Awaitable
from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery

# User so'nggi so'rov vaqtlari
_last_call: Dict[int, float] = {}

RATE_LIMIT = 0.5  # 0.5 soniya — yetarli
BLOCK_DURATION = 10  # Spam qilganda 10 soniya (30 emas)
SPAM_THRESHOLD = 5  # 5 marta tez bosgan bo'lsa bloklash
_spam_count: Dict[int, int] = {}
_blocked_users: Dict[int, float] = {}


class ThrottlingMiddleware(BaseMiddleware):
    async def __call__(
            self,
            handler: Callable[[Message, Dict[str, Any]], Awaitable[Any]],
            event: Message,
            data: Dict[str, Any]
    ) -> Any:
        user_id = event.from_user.id if event.from_user else None
        if not user_id:
            return await handler(event, data)

        now = time.time()

        # Bloklangan?
        if user_id in _blocked_users:
            if now - _blocked_users[user_id] < BLOCK_DURATION:
                return  # Xabar bermay o'tkazib yubor
            else:
                del _blocked_users[user_id]
                _spam_count[user_id] = 0

        # Rate limit tekshirish
        if user_id in _last_call:
            diff = now - _last_call[user_id]
            if diff < RATE_LIMIT:
                _spam_count[user_id] = _spam_count.get(user_id, 0) + 1
                if _spam_count.get(user_id, 0) >= SPAM_THRESHOLD:
                    _blocked_users[user_id] = now
                return  # Xabar bermay o'tkazib yubor
            else:
                _spam_count[user_id] = 0

        _last_call[user_id] = now
        return await handler(event, data)


class CallbackThrottlingMiddleware(BaseMiddleware):
    async def __call__(
            self,
            handler: Callable[[CallbackQuery, Dict[str, Any]], Awaitable[Any]],
            event: CallbackQuery,
            data: Dict[str, Any]
    ) -> Any:
        user_id = event.from_user.id if event.from_user else None
        if not user_id:
            return await handler(event, data)

        now = time.time()

        if user_id in _blocked_users:
            if now - _blocked_users[user_id] < BLOCK_DURATION:
                await event.answer("⛔ Biroz kuting.", show_alert=False)
                return
            else:
                del _blocked_users[user_id]

        if user_id in _last_call:
            diff = now - _last_call[user_id]
            if diff < 0.3:
                return  # Xabar bermay o'tkazib yubor

        _last_call[user_id] = now
        return await handler(event, data)

def prune_throttling(max_age: int = 3600) -> int:
    """Eski yozuvlarni o'chiradi (aks holda har yangi foydalanuvchi bilan lug'at abadiy o'sib boradi)."""
    now, removed = time.time(), 0
    for uid, t in list(_last_call.items()):
        if now - t > max_age:
            _last_call.pop(uid, None)
            removed += 1
    for uid, t in list(_blocked_users.items()):
        if now - t >= BLOCK_DURATION:
            _blocked_users.pop(uid, None)
            removed += 1
    for uid in list(_spam_count):
        if uid not in _last_call:
            _spam_count.pop(uid, None)
            removed += 1
    return removed
