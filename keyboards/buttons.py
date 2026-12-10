import re

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton

from locales.texts import t, TEXTS
from utils.downloader import VIDEO_MAX_HEIGHT

# Reply-tugmalar matni (har bir tilda) — handlerlar shu matnlar bo'yicha ishlaydi.
# "Aniqlash va matn" bitta tugma; ESKI tugmalar ("Musiqani aniqlash", "Qo'shiq matni") ham shu oqimga yo'naltiriladi
# (foydalanuvchilarning telefonida eski klaviatura qolgan bo'lishi mumkin).
BTN_FIND_TEXTS = ({TEXTS[lg]["btn_find"] for lg in TEXTS} | {TEXTS[lg]["btn_download"] for lg in TEXTS}
                  | {TEXTS[lg]["btn_lyrics"] for lg in TEXTS})
BTN_COMPLAINT_TEXTS = {TEXTS[lg]["btn_complaint"] for lg in TEXTS}
BTN_LANGUAGE_TEXTS = {TEXTS[lg]["btn_language"] for lg in TEXTS}
MENU_TEXTS = BTN_FIND_TEXTS | BTN_COMPLAINT_TEXTS | BTN_LANGUAGE_TEXTS


def user_main_menu(lang: str = "uz") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t(lang, "btn_find"))],
            [KeyboardButton(text=t(lang, "btn_complaint")), KeyboardButton(text=t(lang, "btn_language"))],
        ],
        resize_keyboard=True,
    )


def language_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇺🇿 O'zbek", callback_data="lang_uz")],
        [InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang_ru")],
        [InlineKeyboardButton(text="🇬🇧 English", callback_data="lang_en")],
        [InlineKeyboardButton(text="🇪🇸 Español", callback_data="lang_es")],
        [InlineKeyboardButton(text="🇹🇷 Türkçe", callback_data="lang_tr")],
        [InlineKeyboardButton(text="🇩🇪 Deutsch", callback_data="lang_de")],
    ])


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


def link_actions_kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(lang, "btn_audio"), callback_data="dl_audio")],
        [InlineKeyboardButton(text=t(lang, "btn_video", h=VIDEO_MAX_HEIGHT), callback_data="dl_video")],
        [InlineKeyboardButton(text=t(lang, "btn_recognize"), callback_data="dl_recog")],
    ])


def recognized_actions_kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(lang, "btn_audio"), callback_data="rec_dl")],
        [InlineKeyboardButton(text=t(lang, "btn_lyrics_inline"), callback_data="rec_lyr")],
    ])


def subscribe_kb(lang: str, channel: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(lang, "btn_join_channel"), url=f"https://t.me/{channel.lstrip('@')}")],
        [InlineKeyboardButton(text=t(lang, "btn_joined"), callback_data="check_subscription")],
    ])


def admin_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Statistika (userlar)", callback_data="adm_stats")],
        [InlineKeyboardButton(text="📢 Xabar yuborish (reklama)", callback_data="adm_bcast")],
        [InlineKeyboardButton(text="📬 Shikoyatlar", callback_data="adm_cmp")],
        [InlineKeyboardButton(text="🩺 Diagnostika (sekinlik/xatolar)", callback_data="adm_diag")],
        [InlineKeyboardButton(text="🎞 Kutish stikeri / GIF", callback_data="adm_wmedia")],
        [InlineKeyboardButton(text="🔄 Kutubxonalarni yangilash", callback_data="adm_update")],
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


def complaint_admin_kb(cid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✉️ Javob berish", callback_data=f"cmp_reply_{cid}"),
        InlineKeyboardButton(text="✅ Yopish", callback_data=f"cmp_close_{cid}"),
    ]])


def admin_update_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Hammasini yangilash", callback_data="adm_upd_all")],
        [InlineKeyboardButton(text="⬇️ Faqat yt-dlp (yuklash)", callback_data="adm_upd_ytdlp")],
        [InlineKeyboardButton(text="🎤 Faqat shazamio (musiqa aniqlash)", callback_data="adm_upd_shazam")],
        [InlineKeyboardButton(text="🔙 Orqaga", callback_data="adm_back")],
    ])


def admin_back_kb(refresh: str = "") -> InlineKeyboardMarkup:
    rows = []
    if refresh:
        rows.append([InlineKeyboardButton(text="🔁 Yangilash", callback_data=refresh)])
    rows.append([InlineKeyboardButton(text="🔙 Orqaga", callback_data="adm_back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
