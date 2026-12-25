# VOXLINK LITE - TARJIMALAR (uz / ru / en)

TEXTS = {'uz': {'btn_language': "🌐 Til: O'zbek 🇺🇿",
        'choose_language': '🌐 Tilni tanlang:',
        'language_set': "✅ Til o'zgartirildi: O'zbek 🇺🇿",
        'searching': '🔍 Qidirilmoqda...',
        'not_found': '❌ Hech narsa topilmadi. Boshqa nom yoki link yuboring.',
        'downloading_audio': '⏳ {fmt} formatda yuklab olinmoqda...',
        'recognizing': '🎤 Musiqa aniqlanmoqda...',
        'err_invalid_link': "❌ To'g'ri http(s) link yuboring.",
        'err_generic_e': '❌ Xatolik: {e}',
        'err_music_not_found': "❌ Musiqa aniqlanmadi.\n\n🔍 Qo'shiq nomini yozing:",
        'sub_required': "⚠️ <b>Botdan foydalanish uchun kanalimizga a'zo bo'ling!</b>\n"
                        '\n'
                        '📢 {channel_name}\n'
                        '\n'
                        "A'zo bo'lgach <b>✅ A'zo bo'ldim</b> tugmasini bosing.",
        'btn_join_channel': "📢 Kanalga a'zo bo'lish",
        'btn_joined': "✅ A'zo bo'ldim",
        'sub_thanks': '✅ Rahmat! Endi botdan foydalanishingiz mumkin.',
        'sub_not_yet': "❌ Hali a'zo bo'lmadingiz!",
        'err_send_failed': "❌ Yuborishda xatolik.\n\n💡 Audio yuklab ko'ring — ancha tez ishlaydi!",
        'results_all': '🎵🎬 <b>Natijalar:</b>',
        'welcome': '👋 Salom! Men musiqa topuvchi botman.\n'
                   '\n'
                   "🔗 Havola yuboring (YouTube, Instagram, X, TikTok...) — undagi qo'shiqni aniqlayman.\n"
                   "🔍 Qo'shiq nomini yozing — topib beraman.\n"
                   '🎤 Ovozli xabar, audio yoki qisqa video (20 MB gacha) yuboring — nomini aniqlayman.',
        'btn_audio': '🎵 Audio (MP3) yuklab olish',
        'recognized': '🎤 <b>Musiqa aniqlandi!</b>\n\n🎵 <b>{title}</b>\n👤 {artist}',
        'too_long': "⚠️ Audio juda uzun (eng ko'pi {max} daqiqa).",
        'too_big': '⚠️ Fayl Telegram chegarasidan (50 MB) katta. Qisqaroq audio tanlang.',
        'busy': "⏳ Oldingi so'rovingiz hali bajarilmoqda, biroz kuting.",
        'queue_full': "🚦 Hozir bot juda band — so'rovlar ko'p. 1–2 daqiqadan keyin qayta urinib ko'ring, "
                      'iltimos 🙏',
        'rate_limit': "⏳ Soatlik limitga yetdingiz ({limit} ta). Keyinroq urinib ko'ring.",
        'expired': "❌ So'rov muddati tugagan, qaytadan yuboring.",
        'service_down': "⚠️ Musiqa aniqlash xizmati vaqtincha ishlamayapti. Birozdan keyin urinib ko'ring.",
        'file_too_big_in': '⚠️ Fayl juda katta! 20 MB dan kichik yuboring.',
        'ffmpeg_missing': "⚠️ Serverda ffmpeg o'rnatilmagan, shuning uchun bu amal hozir ishlamaydi. "
                          'Administratorga xabar bering.',
        'uploading': '📤 Yuborilmoqda...',
        'generic_error': "⚠️ Kutilmagan xatolik yuz berdi. Birozdan keyin yana urinib ko'ring.",
        'btn_find': '🎤 Musiqa topish',
        'find_prompt': '👋 Salom! Men musiqa topuvchi botman.\n'
                       '\n'
                       "🔗 Havola yuboring (YouTube, Instagram, X, TikTok...) — undagi qo'shiqni aniqlayman.\n"
                       "🔍 Qo'shiq nomini yozing — topib beraman.\n"
                       '🎤 Ovozli xabar, audio yoki qisqa video (20 MB gacha) yuboring — nomini aniqlayman.'},
 'ru': {'btn_language': '🌐 Язык: Русский 🇷🇺',
        'choose_language': '🌐 Выберите язык:',
        'language_set': '✅ Язык изменён: Русский 🇷🇺',
        'searching': '🔍 Идёт поиск...',
        'not_found': '❌ Ничего не найдено. Попробуйте другой запрос.',
        'downloading_audio': '⏳ Скачивание в формате {fmt}...',
        'recognizing': '🎤 Распознаю музыку...',
        'err_invalid_link': '❌ Отправьте корректную http(s) ссылку.',
        'err_generic_e': '❌ Ошибка: {e}',
        'err_music_not_found': '❌ Музыка не распознана.\n\n🔍 Напишите название песни:',
        'sub_required': '⚠️ <b>Чтобы использовать бота, подпишитесь на наш канал!</b>\n'
                        '\n'
                        '📢 {channel_name}\n'
                        '\n'
                        'После подписки нажмите кнопку <b>✅ Я подписался</b>.',
        'btn_join_channel': '📢 Подписаться на канал',
        'btn_joined': '✅ Я подписался',
        'sub_thanks': '✅ Спасибо! Теперь вы можете пользоваться ботом.',
        'sub_not_yet': '❌ Вы ещё не подписались!',
        'err_send_failed': '❌ Ошибка при отправке.\n'
                           '\n'
                           '💡 Попробуйте скачать аудио — это работает намного быстрее!',
        'results_all': '🎵🎬 <b>Результаты:</b>',
        'welcome': '👋 Привет! Я бот для поиска музыки.\n'
                   '\n'
                   '🔗 Отправьте ссылку (YouTube, Instagram, X, TikTok...) — определю песню из неё.\n'
                   '🔍 Напишите название песни — найду её.\n'
                   '🎤 Отправьте голосовое, аудио или короткое видео (до 20 МБ) — определю название.',
        'btn_audio': '🎵 Скачать аудио (MP3)',
        'recognized': '🎤 <b>Музыка распознана!</b>\n\n🎵 <b>{title}</b>\n👤 {artist}',
        'too_long': '⚠️ Аудио слишком длинное (максимум {max} мин.).',
        'too_big': '⚠️ Файл больше лимита Telegram (50 МБ). Выберите аудио покороче.',
        'busy': '⏳ Предыдущий запрос ещё выполняется, подождите.',
        'queue_full': '🚦 Сейчас бот очень загружен. Попробуйте снова через 1–2 минуты, пожалуйста 🙏',
        'rate_limit': '⏳ Вы достигли часового лимита ({limit}). Попробуйте позже.',
        'expired': '❌ Запрос устарел, отправьте заново.',
        'service_down': '⚠️ Сервис распознавания временно недоступен. Попробуйте чуть позже.',
        'file_too_big_in': '⚠️ Файл слишком большой! Отправьте до 20 МБ.',
        'ffmpeg_missing': '⚠️ На сервере не установлен ffmpeg, поэтому это действие сейчас недоступно. '
                          'Сообщите администратору.',
        'uploading': '📤 Отправляется...',
        'generic_error': '⚠️ Произошла непредвиденная ошибка. Попробуйте ещё раз чуть позже.',
        'btn_find': '🎤 Найти музыку',
        'find_prompt': '👋 Привет! Я бот для поиска музыки.\n'
                       '\n'
                       '🔗 Отправьте ссылку (YouTube, Instagram, X, TikTok...) — определю песню из неё.\n'
                       '🔍 Напишите название песни — найду её.\n'
                       '🎤 Отправьте голосовое, аудио или короткое видео (до 20 МБ) — определю название.'},
 'en': {'btn_language': '🌐 Language: English 🇬🇧',
        'choose_language': '🌐 Choose language:',
        'language_set': '✅ Language changed: English 🇬🇧',
        'searching': '🔍 Searching...',
        'not_found': '❌ Nothing found. Try another request.',
        'downloading_audio': '⏳ Downloading {fmt}...',
        'recognizing': '🎤 Recognizing music...',
        'err_invalid_link': '❌ Please send a valid http(s) link.',
        'err_generic_e': '❌ Error: {e}',
        'err_music_not_found': '❌ Music not recognized.\n\n🔍 Enter song name:',
        'sub_required': '⚠️ <b>Please subscribe to our channel to use the bot!</b>\n'
                        '\n'
                        '📢 {channel_name}\n'
                        '\n'
                        "After subscribing, tap <b>✅ I've subscribed</b>.",
        'btn_join_channel': '📢 Join channel',
        'btn_joined': "✅ I've subscribed",
        'sub_thanks': '✅ Thanks! You can now use the bot.',
        'sub_not_yet': "❌ You haven't subscribed yet!",
        'err_send_failed': "❌ Failed to send.\n\n💡 Try downloading the audio instead — it's much faster!",
        'results_all': '🎵🎬 <b>Results:</b>',
        'welcome': "👋 Hi! I'm a music finder bot.\n"
                   '\n'
                   "🔗 Send a link (YouTube, Instagram, X, TikTok...) and I'll identify the song in it.\n"
                   "🔍 Type a song name and I'll find it.\n"
                   "🎤 Send a voice message, audio or a short video (up to 20 MB) and I'll recognize it.",
        'btn_audio': '🎵 Download audio (MP3)',
        'recognized': '🎤 <b>Music recognized!</b>\n\n🎵 <b>{title}</b>\n👤 {artist}',
        'too_long': '⚠️ The audio is too long (max {max} minutes).',
        'too_big': "⚠️ The file exceeds Telegram's 50 MB limit. Pick a shorter audio.",
        'busy': '⏳ Your previous request is still running, please wait.',
        'queue_full': '🚦 The bot is very busy right now. Please try again in 1–2 minutes 🙏',
        'rate_limit': "⏳ You've reached the hourly limit ({limit}). Please try again later.",
        'expired': '❌ This request has expired, please send it again.',
        'service_down': '⚠️ The recognition service is temporarily unavailable. Try again shortly.',
        'file_too_big_in': '⚠️ File too large! Send one under 20 MB.',
        'ffmpeg_missing': '⚠️ ffmpeg is not installed on the server, so this action is unavailable right '
                          'now. Please tell the administrator.',
        'uploading': '📤 Sending...',
        'generic_error': '⚠️ An unexpected error occurred. Please try again shortly.',
        'btn_find': '🎤 Find music',
        'find_prompt': "👋 Hi! I'm a music finder bot.\n"
                       '\n'
                       "🔗 Send a link (YouTube, Instagram, X, TikTok...) and I'll identify the song in it.\n"
                       "🔍 Type a song name and I'll find it.\n"
                       "🎤 Send a voice message, audio or a short video (up to 20 MB) and I'll recognize it."}}


def t(lang: str, key: str, **kwargs) -> str:
    """Tarjima olish (til topilmasa — o'zbekcha, kalit topilmasa — kalitning o'zi)."""
    lang = lang if lang in TEXTS else "uz"
    text = TEXTS[lang].get(key, TEXTS["uz"].get(key, key))
    if kwargs:
        try:
            text = text.format(**kwargs)
        except Exception:
            pass
    return text
