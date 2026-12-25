import re

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton

from locales.texts import t, TEXTS

# Reply-tugmalar matni (har bir tilda) — handlerlar shu matnlar bo'yicha ishlaydi
BTN_FIND_TEXTS = {TEXTS[lg]["btn_find"] for lg in TEXTS}
BTN_LANGUAGE_TEXTS = {TEXTS[lg]["btn_language"] for lg in TEXTS}


def search_results_kb(results: list) -> InlineKeyboardMarkup:
    rows = []
    for i, r in enumerate(results):
        dur = int(r.get("duration") or 0)
        title = (r.get("title") or "?")
        title = title[:35] + "..." if len(title) > 35 else title
        # Tugma ma'lumotida video ID bor — xotira (server qayta ishga tushganda yo'qoladi) kerak emas
        rid = str(r.get("id") or "")
        cb = f"pick_{rid}" if re.fullmatch(r"[\w-]{11}", rid) else f"pick_{i}"
        rows.append([InlineKeyboardButton(text=f"{i + 1}. {title} ({dur // 60}:{dur % 60:02d})", callback_data=cb)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def subscribe_kb(lang: str, channel: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(lang, "btn_join_channel"), url=f"https://t.me/{channel.lstrip('@')}")],
        [InlineKeyboardButton(text=t(lang, "btn_joined"), callback_data="check_subscription")],
    ])


def admin_bcast_confirm_kb(total: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"✅ Yuborish ({total} ta)", callback_data="bc_go")],
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="bc_cancel")],
    ])


def admin_bcast_stop_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⛔ To'xtatish", callback_data="bc_stop")],
    ])


def admin_wmedia_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🗑 Hammasini o'chirish", callback_data="wm_clear")],
        [InlineKeyboardButton(text="🔙 Orqaga", callback_data="adm_back")],
    ])


def admin_back_kb(refresh: str = "") -> InlineKeyboardMarkup:
    rows = []
    if refresh:
        rows.append([InlineKeyboardButton(text="🔁 Yangilash", callback_data=refresh)])
    rows.append([InlineKeyboardButton(text="🔙 Orqaga", callback_data="adm_back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def user_main_menu(lang: str = "uz") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t(lang, "btn_find"))], [KeyboardButton(text=t(lang, "btn_language"))]],
        resize_keyboard=True,
    )


def language_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇺🇿 O'zbek", callback_data="lang_uz")],
        [InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang_ru")],
        [InlineKeyboardButton(text="🇬🇧 English", callback_data="lang_en")],
    ])


def recognized_actions_kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(lang, "btn_audio"), callback_data="rec_dl")],
    ])


def admin_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Statistika (userlar)", callback_data="adm_stats")],
        [InlineKeyboardButton(text="📢 Xabar yuborish (reklama)", callback_data="adm_bcast")],
        [InlineKeyboardButton(text="🎞 Kutish stikeri / GIF", callback_data="adm_wmedia")],
    ])
