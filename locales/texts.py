# VOXLINK LITE - TARJIMALAR (uz / ru / en / es / tr / de)

TEXTS = {'uz': {'channel': '📢 Kanalimiz',
        'btn_download': '🎤 Musiqani aniqlash',
        'btn_lyrics': "🎵 Qo'shiq matni",
        'btn_language': "🌐 Til: O'zbek 🇺🇿",
        'choose_language': '🌐 Tilni tanlang:',
        'language_set': "✅ Til o'zgartirildi: O'zbek 🇺🇿",
        'searching': '🔍 Qidirilmoqda...',
        'not_found': '❌ Hech narsa topilmadi. Boshqa nom yoki link yuboring.',
        'getting_info': "⏳ Ma'lumot olinmoqda...",
        'downloading_audio': '⏳ {fmt} formatda yuklab olinmoqda...',
        'home': '🏠 Bosh menyu',
        'recognizing': '🎤 Musiqa aniqlanmoqda...',
        'err_invalid_link': "❌ To'g'ri http(s) link yuboring.",
        'err_info_not_received': "❌ Ma'lumot olinmadi: {err}\n\nBoshqa link bilan urinib ko'ring.",
        'err_generic_e': '❌ Xatolik: {e}',
        'err_music_not_found': "❌ Musiqa aniqlanmadi.\n\n🔍 Qo'shiq nomini yozing:",
        'lyrics_search_prompt': "🎵 <b>Qo'shiq matni / Qidiruv</b>\n"
                                '\n'
                                'Quyidagilardan birini yozing:\n'
                                '\n'
                                "🔤 <b>Qo'shiq nomi</b> — matni chiqadi\n"
                                "📝 <b>3-4 so'z</b> — asl qo'shiq topiladi\n"
                                '\n'
                                "<i>Misol: 'the club isn't the best place'</i>",
        'lyrics_loading': "📝 Qo'shiq matni olinmoqda...",
        'lyrics_not_found': "❌ Qo'shiq matni topilmadi.",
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
        'btn_search_other': '🔍 Boshqa qidirish',
        'cancel': '❌ Bekor qilindi.',
        'back': '🔙 Orqaga',
        'welcome': '👋 Salom! Men musiqa botiman.\n'
                   '\n'
                   '🔗 Havola yuboring (YouTube, TikTok, Instagram...) — audio (MP3) qilib beraman.\n'
                   "🔍 Qo'shiq nomini yozing — topib beraman.\n"
                   "🎤 Ovozli xabar, audio yoki qisqa video yuboring — qo'shiq nomini aniqlayman.",
        'recognize_prompt': "🎤 Qo'shiq parchasini yuboring: ovozli xabar, audio yoki qisqa video (20 MB gacha).",
        'btn_audio': '🎵 Audio (MP3) yuklab olish',
        'btn_recognize': '🎤 Musiqani aniqlash',
        'btn_lyrics_inline': "📝 Qo'shiq matni",
        'link_info': '🎵 <b>{title}</b>\n⏱ {dur}\n\nNima qilamiz?',
        'recognized': '🎤 <b>Musiqa aniqlandi!</b>\n\n🎵 <b>{title}</b>\n👤 {artist}',
        'too_long': "⚠️ Audio juda uzun (eng ko'pi {max} daqiqa).",
        'too_big': '⚠️ Fayl Telegram chegarasidan (50 MB) katta. Qisqaroq audio tanlang.',
        'busy': "⏳ Oldingi so'rovingiz hali bajarilmoqda, biroz kuting.",
        'queue_full': "🚦 Hozir bot juda band — so'rovlar ko'p. 1–2 daqiqadan keyin qayta urinib ko'ring, iltimos 🙏",
        'rate_limit': "⏳ Soatlik limitga yetdingiz ({limit} ta). Keyinroq urinib ko'ring.",
        'expired': "❌ So'rov muddati tugagan, qaytadan yuboring.",
        'service_down': "⚠️ Musiqa aniqlash xizmati vaqtincha ishlamayapti. Birozdan keyin urinib ko'ring.",
        'file_too_big_in': '⚠️ Fayl juda katta! 20 MB dan kichik yuboring.',
        'btn_video': '🎬 Video (yengil, {h}p gacha)',
        'downloading_video': '⏳ Video yuklanmoqda...',
        'video_too_long': "⚠️ Video juda uzun (eng ko'pi {max} daqiqa). Audio (MP3) yuklab ko'ring.",
        'ffmpeg_missing': "⚠️ Serverda ffmpeg o'rnatilmagan, shuning uchun bu amal hozir ishlamaydi. Administratorga xabar bering.",
        'uploading': '📤 Yuborilmoqda...',
        'job_resumed': "♻️ Server qayta ishga tushdi — so'rovingiz avtomatik davom ettirilmoqda, biroz kuting...",
        'job_lost': "⚠️ Kechirasiz, server qayta ishga tushgani sababli so'rovingiz bajarilmadi. Iltimos, uni yana yuboring.",
        'generic_error': "⚠️ Kutilmagan xatolik yuz berdi. Birozdan keyin yana urinib ko'ring.",
        'btn_find': '🎤 Aniqlash va matn',
        'find_prompt': '🎤 <b>Musiqa aniqlash va matn</b>\n'
                       '\n'
                       "• Qo'shiq parchasini yuboring (ovozli xabar, audio yoki qisqa video, 20 MB gacha) — nomini aniqlayman.\n"
                       "• <b>Havola</b> (YouTube, TikTok, Instagram...) yuboring — undagi qo'shiqni aniqlayman.\n"
                       "• Yoki qo'shiq <b>nomini</b> / matnidan parchani yozing — matnini topib beraman.",
        'btn_complaint': '📝 Shikoyat',
        'complaint_prompt': '📝 <b>Shikoyat yoki taklif</b>\n'
                            '\n'
                            "Muammoni yozing. Matn, skrinshot, video yoki ovozli xabar yuborishingiz mumkin — hammasi <b>to'liq "
                            'adminga</b> yetkaziladi, javob shu yerga keladi.\n'
                            '\n'
                            'Bekor qilish: /cancel',
        'complaint_sent': '✅ Shikoyatingiz adminga yuborildi (№{id}). Javob kelsa, shu yerga yuboramiz.',
        'complaint_limit': "⏳ Soatiga ko'pi bilan {limit} ta shikoyat yuborish mumkin. Keyinroq urinib ko'ring.",
        'complaint_unavailable': "⚠️ Hozircha shikoyat qabul qilinmayapti. Keyinroq urinib ko'ring.",
        'complaint_reply': '📩 <b>Admin javobi</b> (shikoyat №{id}):\n\n{text}',
        'complaint_cancelled': '❌ Bekor qilindi.'},
 'ru': {'channel': '📢 Наш канал',
        'btn_download': '🎤 Распознать музыку',
        'btn_lyrics': '🎵 Текст песни',
        'btn_language': '🌐 Язык: Русский 🇷🇺',
        'choose_language': '🌐 Выберите язык:',
        'language_set': '✅ Язык изменён: Русский 🇷🇺',
        'searching': '🔍 Идёт поиск...',
        'not_found': '❌ Ничего не найдено. Попробуйте другой запрос.',
        'getting_info': '⏳ Получение информации...',
        'downloading_audio': '⏳ Скачивание в формате {fmt}...',
        'home': '🏠 Главное меню',
        'recognizing': '🎤 Распознаю музыку...',
        'err_invalid_link': '❌ Отправьте корректную http(s) ссылку.',
        'err_info_not_received': '❌ Не удалось получить данные: {err}\n\nПопробуйте другую ссылку.',
        'err_generic_e': '❌ Ошибка: {e}',
        'err_music_not_found': '❌ Музыка не распознана.\n\n🔍 Напишите название песни:',
        'lyrics_search_prompt': '🎵 <b>Текст песни / Поиск</b>\n'
                                '\n'
                                'Введите одно из следующего:\n'
                                '\n'
                                '🔤 <b>Название песни</b> — покажет текст\n'
                                '📝 <b>3-4 слова</b> — найдёт оригинальную песню\n'
                                '\n'
                                "<i>Пример: 'the club isn't the best place'</i>",
        'lyrics_loading': '📝 Загружаю текст песни...',
        'lyrics_not_found': '❌ Текст песни не найден.',
        'sub_required': '⚠️ <b>Чтобы использовать бота, подпишитесь на наш канал!</b>\n'
                        '\n'
                        '📢 {channel_name}\n'
                        '\n'
                        'После подписки нажмите кнопку <b>✅ Я подписался</b>.',
        'btn_join_channel': '📢 Подписаться на канал',
        'btn_joined': '✅ Я подписался',
        'sub_thanks': '✅ Спасибо! Теперь вы можете пользоваться ботом.',
        'sub_not_yet': '❌ Вы ещё не подписались!',
        'err_send_failed': '❌ Ошибка при отправке.\n\n💡 Попробуйте скачать аудио — это работает намного быстрее!',
        'results_all': '🎵🎬 <b>Результаты:</b>',
        'btn_search_other': '🔍 Искать другое',
        'cancel': '❌ Отменено.',
        'back': '🔙 Назад',
        'welcome': '👋 Привет! Я музыкальный бот.\n'
                   '\n'
                   '🔗 Отправьте ссылку (YouTube, TikTok, Instagram...) — пришлю аудио (MP3).\n'
                   '🔍 Напишите название песни — найду её.\n'
                   '🎤 Отправьте голосовое, аудио или короткое видео — определю песню.',
        'recognize_prompt': '🎤 Отправьте фрагмент песни: голосовое, аудио или короткое видео (до 20 МБ).',
        'btn_audio': '🎵 Скачать аудио (MP3)',
        'btn_recognize': '🎤 Распознать музыку',
        'btn_lyrics_inline': '📝 Текст песни',
        'link_info': '🎵 <b>{title}</b>\n⏱ {dur}\n\nЧто делаем?',
        'recognized': '🎤 <b>Музыка распознана!</b>\n\n🎵 <b>{title}</b>\n👤 {artist}',
        'too_long': '⚠️ Аудио слишком длинное (максимум {max} мин.).',
        'too_big': '⚠️ Файл больше лимита Telegram (50 МБ). Выберите аудио покороче.',
        'busy': '⏳ Предыдущий запрос ещё выполняется, подождите.',
        'queue_full': '🚦 Сейчас бот очень загружен. Попробуйте снова через 1–2 минуты, пожалуйста 🙏',
        'rate_limit': '⏳ Вы достигли часового лимита ({limit}). Попробуйте позже.',
        'expired': '❌ Запрос устарел, отправьте заново.',
        'service_down': '⚠️ Сервис распознавания временно недоступен. Попробуйте чуть позже.',
        'file_too_big_in': '⚠️ Файл слишком большой! Отправьте до 20 МБ.',
        'btn_video': '🎬 Видео (лёгкое, до {h}p)',
        'downloading_video': '⏳ Видео загружается...',
        'video_too_long': '⚠️ Видео слишком длинное (максимум {max} мин.). Попробуйте скачать аудио (MP3).',
        'ffmpeg_missing': '⚠️ На сервере не установлен ffmpeg, поэтому это действие сейчас недоступно. Сообщите администратору.',
        'uploading': '📤 Отправляется...',
        'job_resumed': '♻️ Сервер перезапустился — ваш запрос автоматически продолжается, подождите немного...',
        'job_lost': '⚠️ Извините, из-за перезапуска сервера ваш запрос не был выполнен. Пожалуйста, отправьте его ещё раз.',
        'generic_error': '⚠️ Произошла непредвиденная ошибка. Попробуйте ещё раз чуть позже.',
        'btn_find': '🎤 Распознать и текст',
        'find_prompt': '🎤 <b>Распознавание музыки и текст</b>\n'
                       '\n'
                       '• Отправьте фрагмент песни (голосовое, аудио или короткое видео, до 20 МБ) — определю название.\n'
                       '• Отправьте <b>ссылку</b> (YouTube, TikTok, Instagram...) — определю песню из неё.\n'
                       '• Или напишите <b>название</b> / фрагмент текста песни — найду текст.',
        'btn_complaint': '📝 Жалоба',
        'complaint_prompt': '📝 <b>Жалоба или предложение</b>\n'
                            '\n'
                            'Опишите проблему. Можно отправить текст, скриншот, видео или голосовое — всё будет доставлено администратору '
                            '<b>полностью</b>, ответ придёт сюда.\n'
                            '\n'
                            'Отмена: /cancel',
        'complaint_sent': '✅ Ваша жалоба отправлена администратору (№{id}). Ответ придёт сюда.',
        'complaint_limit': '⏳ В час можно отправить не более {limit} жалоб. Попробуйте позже.',
        'complaint_unavailable': '⚠️ Сейчас жалобы не принимаются. Попробуйте позже.',
        'complaint_reply': '📩 <b>Ответ администратора</b> (жалоба №{id}):\n\n{text}',
        'complaint_cancelled': '❌ Отменено.'},
 'en': {'channel': '📢 Our channel',
        'btn_download': '🎤 Recognize music',
        'btn_lyrics': '🎵 Song Lyrics',
        'btn_language': '🌐 Language: English 🇬🇧',
        'choose_language': '🌐 Choose language:',
        'language_set': '✅ Language changed: English 🇬🇧',
        'searching': '🔍 Searching...',
        'not_found': '❌ Nothing found. Try another request.',
        'getting_info': '⏳ Getting info...',
        'downloading_audio': '⏳ Downloading {fmt}...',
        'home': '🏠 Main menu',
        'recognizing': '🎤 Recognizing music...',
        'err_invalid_link': '❌ Please send a valid http(s) link.',
        'err_info_not_received': "❌ Couldn't get info: {err}\n\nTry another link.",
        'err_generic_e': '❌ Error: {e}',
        'err_music_not_found': '❌ Music not recognized.\n\n🔍 Enter song name:',
        'lyrics_search_prompt': '🎵 <b>Song Lyrics / Search</b>\n'
                                '\n'
                                'Enter one of the following:\n'
                                '\n'
                                '🔤 <b>Song name</b> — shows lyrics\n'
                                '📝 <b>3-4 words</b> — finds the original song\n'
                                '\n'
                                "<i>Example: 'the club isn't the best place'</i>",
        'lyrics_loading': '📝 Getting lyrics...',
        'lyrics_not_found': '❌ Lyrics not found.',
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
        'btn_search_other': '🔍 Search again',
        'cancel': '❌ Cancelled.',
        'back': '🔙 Back',
        'welcome': "👋 Hi! I'm a music bot.\n"
                   '\n'
                   "🔗 Send a link (YouTube, TikTok, Instagram...) and I'll give you the audio (MP3).\n"
                   "🔍 Type a song name and I'll find it.\n"
                   "🎤 Send a voice message, audio or a short video and I'll recognize the song.",
        'recognize_prompt': '🎤 Send a song snippet: a voice message, audio or a short video (up to 20 MB).',
        'btn_audio': '🎵 Download audio (MP3)',
        'btn_recognize': '🎤 Recognize music',
        'btn_lyrics_inline': '📝 Lyrics',
        'link_info': '🎵 <b>{title}</b>\n⏱ {dur}\n\nWhat shall we do?',
        'recognized': '🎤 <b>Music recognized!</b>\n\n🎵 <b>{title}</b>\n👤 {artist}',
        'too_long': '⚠️ The audio is too long (max {max} minutes).',
        'too_big': "⚠️ The file exceeds Telegram's 50 MB limit. Pick a shorter audio.",
        'busy': '⏳ Your previous request is still running, please wait.',
        'queue_full': '🚦 The bot is very busy right now. Please try again in 1–2 minutes 🙏',
        'rate_limit': "⏳ You've reached the hourly limit ({limit}). Please try again later.",
        'expired': '❌ This request has expired, please send it again.',
        'service_down': '⚠️ The recognition service is temporarily unavailable. Try again shortly.',
        'file_too_big_in': '⚠️ File too large! Send one under 20 MB.',
        'btn_video': '🎬 Video (light, up to {h}p)',
        'downloading_video': '⏳ Downloading video...',
        'video_too_long': '⚠️ The video is too long (max {max} minutes). Try the audio (MP3) instead.',
        'ffmpeg_missing': '⚠️ ffmpeg is not installed on the server, so this action is unavailable right now. Please tell the '
                          'administrator.',
        'uploading': '📤 Sending...',
        'job_resumed': '♻️ The server restarted — your request is being resumed automatically, please wait...',
        'job_lost': '⚠️ Sorry, your request could not be completed because the server restarted. Please send it again.',
        'generic_error': '⚠️ An unexpected error occurred. Please try again shortly.',
        'btn_find': '🎤 Recognize & lyrics',
        'find_prompt': '🎤 <b>Music recognition & lyrics</b>\n'
                       '\n'
                       "• Send a song snippet (voice message, audio or short video, up to 20 MB) — I'll identify it.\n"
                       "• Send a <b>link</b> (YouTube, TikTok, Instagram...) — I'll identify the song in it.\n"
                       "• Or type the <b>song name</b> / a lyrics fragment — I'll find the lyrics.",
        'btn_complaint': '📝 Complaint',
        'complaint_prompt': '📝 <b>Complaint or suggestion</b>\n'
                            '\n'
                            'Describe the problem. You can send text, a screenshot, a video or a voice message — it goes to the admin '
                            '<b>in full</b> and the reply will come here.\n'
                            '\n'
                            'Cancel: /cancel',
        'complaint_sent': '✅ Your complaint was sent to the admin (#{id}). The reply will arrive here.',
        'complaint_limit': '⏳ You can send at most {limit} complaints per hour. Please try later.',
        'complaint_unavailable': '⚠️ Complaints are not being accepted right now. Please try later.',
        'complaint_reply': '📩 <b>Admin reply</b> (complaint #{id}):\n\n{text}',
        'complaint_cancelled': '❌ Cancelled.'},
 'es': {'channel': '📢 Nuestro canal',
        'btn_download': '🎤 Reconocer música',
        'btn_lyrics': '🎵 Letra de canción',
        'btn_language': '🌐 Idioma: Español 🇪🇸',
        'choose_language': '🌐 Elige el idioma:',
        'language_set': '✅ Idioma cambiado: Español 🇪🇸',
        'searching': '🔍 Buscando <b>{query}</b>...',
        'not_found': '❌ No se encontró nada. Prueba con otra búsqueda.',
        'getting_info': '⏳ Obteniendo información...',
        'downloading_audio': '⏳ Descargando {fmt}...',
        'home': '🏠 Menú principal',
        'recognizing': '🎤 Reconociendo música...',
        'err_invalid_link': '❌ Envía un enlace http(s) válido.',
        'err_info_not_received': '❌ No se pudo obtener información: {err}\n\nPrueba con otro enlace.',
        'err_generic_e': '❌ Error: {e}',
        'err_music_not_found': '❌ Música no reconocida.\n\n🔍 Introduce el nombre de la canción:',
        'lyrics_search_prompt': '🎵 <b>Letra / Búsqueda</b>\n'
                                '\n'
                                'Escribe uno de los siguientes:\n'
                                '\n'
                                '🔤 <b>Nombre de canción</b> — muestra la letra\n'
                                '📝 <b>3-4 palabras</b> — encuentra la canción original\n'
                                '\n'
                                "<i>Ejemplo: 'the club isn't the best place'</i>",
        'lyrics_loading': '📝 Obteniendo la letra...',
        'lyrics_not_found': '❌ No se encontró la letra.',
        'sub_required': '⚠️ <b>¡Suscríbete a nuestro canal para usar el bot!</b>\n'
                        '\n'
                        '📢 {channel_name}\n'
                        '\n'
                        'Después de suscribirte, pulsa <b>✅ Ya me suscribí</b>.',
        'btn_join_channel': '📢 Unirse al canal',
        'btn_joined': '✅ Ya me suscribí',
        'sub_thanks': '✅ ¡Gracias! Ya puedes usar el bot.',
        'sub_not_yet': '❌ ¡Aún no te has suscrito!',
        'err_send_failed': '❌ Error al enviar.\n\n💡 Prueba a descargar el audio — ¡es mucho más rápido!',
        'results_all': '🎵🎬 <b>Resultados:</b>',
        'btn_search_other': '🔍 Buscar otra',
        'cancel': '❌ Cancelado.',
        'back': '🔙 Atrás',
        'welcome': '👋 ¡Hola! Soy un bot de música.\n'
                   '\n'
                   '🔗 Envía un enlace (YouTube, TikTok, Instagram...) y te doy el audio (MP3).\n'
                   '🔍 Escribe el nombre de una canción y la busco.\n'
                   '🎤 Envía un mensaje de voz, audio o un video corto y reconoceré la canción.',
        'recognize_prompt': '🎤 Envía un fragmento de la canción: mensaje de voz, audio o un video corto (hasta 20 MB).',
        'btn_audio': '🎵 Descargar audio (MP3)',
        'btn_recognize': '🎤 Reconocer música',
        'btn_lyrics_inline': '📝 Letra',
        'link_info': '🎵 <b>{title}</b>\n⏱ {dur}\n\n¿Qué hacemos?',
        'recognized': '🎤 <b>¡Música reconocida!</b>\n\n🎵 <b>{title}</b>\n👤 {artist}',
        'too_long': '⚠️ El audio es demasiado largo (máx. {max} minutos).',
        'too_big': '⚠️ El archivo supera el límite de Telegram (50 MB). Elige un audio más corto.',
        'busy': '⏳ Tu solicitud anterior sigue en curso, espera.',
        'queue_full': '🚦 El bot está muy ocupado ahora. Inténtalo de nuevo en 1–2 minutos, por favor 🙏',
        'rate_limit': '⏳ Has alcanzado el límite por hora ({limit}). Inténtalo más tarde.',
        'expired': '❌ La solicitud caducó, envíala de nuevo.',
        'service_down': '⚠️ El servicio de reconocimiento no está disponible temporalmente. Inténtalo en un rato.',
        'file_too_big_in': '⚠️ ¡Archivo demasiado grande! Envía uno de menos de 20 MB.',
        'btn_video': '🎬 Vídeo (ligero, hasta {h}p)',
        'downloading_video': '⏳ Descargando vídeo...',
        'video_too_long': '⚠️ El vídeo es demasiado largo (máx. {max} minutos). Prueba el audio (MP3).',
        'ffmpeg_missing': '⚠️ ffmpeg no está instalado en el servidor, por eso esta acción no está disponible. Avisa al administrador.',
        'uploading': '📤 Enviando...',
        'job_resumed': '♻️ El servidor se reinició: tu solicitud continúa automáticamente, espera un poco...',
        'job_lost': '⚠️ Lo sentimos, tu solicitud no se completó porque el servidor se reinició. Envíala de nuevo.',
        'generic_error': '⚠️ Ocurrió un error inesperado. Inténtalo de nuevo en un momento.',
        'btn_find': '🎤 Reconocer y letra',
        'find_prompt': '🎤 <b>Reconocer música y letra</b>\n'
                       '\n'
                       '• Envía un fragmento de la canción (mensaje de voz, audio o video corto, hasta 20 MB) — la identifico.\n'
                       '• Envía un <b>enlace</b> (YouTube, TikTok, Instagram...) — identifico la canción.\n'
                       '• O escribe el <b>nombre</b> / un fragmento de la letra — busco la letra.',
        'btn_complaint': '📝 Queja',
        'complaint_prompt': '📝 <b>Queja o sugerencia</b>\n'
                            '\n'
                            'Describe el problema. Puedes enviar texto, captura, video o mensaje de voz: llega al administrador '
                            '<b>completo</b> y la respuesta vendrá aquí.\n'
                            '\n'
                            'Cancelar: /cancel',
        'complaint_sent': '✅ Tu queja fue enviada al administrador (n.º {id}). La respuesta llegará aquí.',
        'complaint_limit': '⏳ Puedes enviar como máximo {limit} quejas por hora. Inténtalo más tarde.',
        'complaint_unavailable': '⚠️ Por ahora no se aceptan quejas. Inténtalo más tarde.',
        'complaint_reply': '📩 <b>Respuesta del administrador</b> (queja n.º {id}):\n\n{text}',
        'complaint_cancelled': '❌ Cancelado.'},
 'tr': {'channel': '📢 Kanalımız',
        'btn_download': '🎤 Müziği tanı',
        'btn_lyrics': '🎵 Şarkı sözü',
        'btn_language': '🌐 Dil: Türkçe 🇹🇷',
        'choose_language': '🌐 Dil seçin:',
        'language_set': '✅ Dil değiştirildi: Türkçe 🇹🇷',
        'searching': '🔍 <b>{query}</b> aranıyor...',
        'not_found': '❌ Hiçbir şey bulunamadı. Başka bir arama deneyin.',
        'getting_info': '⏳ Bilgi alınıyor...',
        'downloading_audio': '⏳ {fmt} indiriliyor...',
        'home': '🏠 Ana menü',
        'recognizing': '🎤 Müzik tanınıyor...',
        'err_invalid_link': '❌ Geçerli bir http(s) linki gönderin.',
        'err_info_not_received': '❌ Bilgi alınamadı: {err}\n\nBaşka bir link deneyin.',
        'err_generic_e': '❌ Hata: {e}',
        'err_music_not_found': '❌ Müzik tanınmadı.\n\n🔍 Şarkı adını girin:',
        'lyrics_search_prompt': '🎵 <b>Şarkı Sözü / Arama</b>\n'
                                '\n'
                                'Aşağıdakilerden birini yazın:\n'
                                '\n'
                                '🔤 <b>Şarkı adı</b> — sözlerini gösterir\n'
                                '📝 <b>3-4 kelime</b> — orijinal şarkıyı bulur\n'
                                '\n'
                                "<i>Örnek: 'the club isn't the best place'</i>",
        'lyrics_loading': '📝 Şarkı sözleri alınıyor...',
        'lyrics_not_found': '❌ Şarkı sözleri bulunamadı.',
        'sub_required': '⚠️ <b>Botu kullanmak için kanalımıza abone olun!</b>\n'
                        '\n'
                        '📢 {channel_name}\n'
                        '\n'
                        'Abone olduktan sonra <b>✅ Abone oldum</b> düğmesine basın.',
        'btn_join_channel': '📢 Kanala katıl',
        'btn_joined': '✅ Abone oldum',
        'sub_thanks': '✅ Teşekkürler! Artık botu kullanabilirsiniz.',
        'sub_not_yet': '❌ Henüz abone olmadınız!',
        'err_send_failed': '❌ Gönderirken hata oluştu.\n\n💡 Ses dosyasını indirmeyi deneyin — çok daha hızlı çalışır!',
        'results_all': '🎵🎬 <b>Sonuçlar:</b>',
        'btn_search_other': '🔍 Başka ara',
        'cancel': '❌ İptal edildi.',
        'back': '🔙 Geri',
        'welcome': '👋 Merhaba! Ben bir müzik botuyum.\n'
                   '\n'
                   '🔗 Bir bağlantı gönderin (YouTube, TikTok, Instagram...) — size sesi (MP3) vereyim.\n'
                   '🔍 Şarkı adını yazın — bulayım.\n'
                   '🎤 Ses mesajı, ses dosyası veya kısa video gönderin — şarkıyı tanıyayım.',
        'recognize_prompt': "🎤 Şarkıdan bir parça gönderin: ses mesajı, ses dosyası veya kısa video (20 MB'a kadar).",
        'btn_audio': '🎵 Sesi indir (MP3)',
        'btn_recognize': '🎤 Müziği tanı',
        'btn_lyrics_inline': '📝 Şarkı sözleri',
        'link_info': '🎵 <b>{title}</b>\n⏱ {dur}\n\nNe yapalım?',
        'recognized': '🎤 <b>Müzik tanındı!</b>\n\n🎵 <b>{title}</b>\n👤 {artist}',
        'too_long': '⚠️ Ses çok uzun (en fazla {max} dakika).',
        'too_big': '⚠️ Dosya Telegram sınırını (50 MB) aşıyor. Daha kısa bir ses seçin.',
        'busy': '⏳ Önceki isteğiniz hâlâ sürüyor, lütfen bekleyin.',
        'queue_full': '🚦 Bot şu an çok yoğun. Lütfen 1–2 dakika sonra tekrar deneyin 🙏',
        'rate_limit': '⏳ Saatlik limite ulaştınız ({limit}). Lütfen daha sonra tekrar deneyin.',
        'expired': '❌ İstek süresi doldu, lütfen tekrar gönderin.',
        'service_down': '⚠️ Müzik tanıma servisi geçici olarak çalışmıyor. Biraz sonra tekrar deneyin.',
        'file_too_big_in': "⚠️ Dosya çok büyük! 20 MB'tan küçük gönderin.",
        'btn_video': "🎬 Video (hafif, {h}p'ye kadar)",
        'downloading_video': '⏳ Video indiriliyor...',
        'video_too_long': '⚠️ Video çok uzun (en fazla {max} dakika). Bunun yerine sesi (MP3) deneyin.',
        'ffmpeg_missing': '⚠️ Sunucuda ffmpeg kurulu değil, bu yüzden bu işlem şu an çalışmıyor. Lütfen yöneticiye bildirin.',
        'uploading': '📤 Gönderiliyor...',
        'job_resumed': '♻️ Sunucu yeniden başladı — isteğiniz otomatik olarak devam ediyor, lütfen bekleyin...',
        'job_lost': '⚠️ Üzgünüz, sunucu yeniden başladığı için isteğiniz tamamlanamadı. Lütfen tekrar gönderin.',
        'generic_error': '⚠️ Beklenmeyen bir hata oluştu. Lütfen biraz sonra tekrar deneyin.',
        'btn_find': '🎤 Tanı ve sözler',
        'find_prompt': '🎤 <b>Müzik tanıma ve sözler</b>\n'
                       '\n'
                       "• Şarkıdan bir parça gönderin (ses mesajı, ses dosyası veya kısa video, 20 MB'a kadar) — tanıyayım.\n"
                       '• Bir <b>bağlantı</b> (YouTube, TikTok, Instagram...) gönderin — şarkıyı tanıyayım.\n'
                       '• Veya şarkı <b>adını</b> / söz parçasını yazın — sözleri bulayım.',
        'btn_complaint': '📝 Şikayet',
        'complaint_prompt': '📝 <b>Şikayet veya öneri</b>\n'
                            '\n'
                            'Sorunu yazın. Metin, ekran görüntüsü, video veya ses mesajı gönderebilirsiniz — yöneticiye <b>eksiksiz</b> '
                            'iletilir, yanıt buraya gelir.\n'
                            '\n'
                            'İptal: /cancel',
        'complaint_sent': '✅ Şikayetiniz yöneticiye iletildi (No: {id}). Yanıt buraya gelecek.',
        'complaint_limit': '⏳ Saatte en fazla {limit} şikayet gönderebilirsiniz. Lütfen daha sonra deneyin.',
        'complaint_unavailable': '⚠️ Şu anda şikayet kabul edilmiyor. Lütfen daha sonra deneyin.',
        'complaint_reply': '📩 <b>Yönetici yanıtı</b> (şikayet No: {id}):\n\n{text}',
        'complaint_cancelled': '❌ İptal edildi.'},
 'de': {'channel': '📢 Unser Kanal',
        'btn_download': '🎤 Musik erkennen',
        'btn_lyrics': '🎵 Songtext',
        'btn_language': '🌐 Sprache: Deutsch 🇩🇪',
        'choose_language': '🌐 Sprache wählen:',
        'language_set': '✅ Sprache geändert: Deutsch 🇩🇪',
        'searching': '🔍 Suche nach <b>{query}</b>...',
        'not_found': '❌ Nichts gefunden. Versuche eine andere Suche.',
        'getting_info': '⏳ Informationen werden abgerufen...',
        'downloading_audio': '⏳ {fmt} wird heruntergeladen...',
        'home': '🏠 Hauptmenü',
        'recognizing': '🎤 Musik wird erkannt...',
        'err_invalid_link': '❌ Bitte sende einen gültigen http(s)-Link.',
        'err_info_not_received': '❌ Informationen konnten nicht abgerufen werden: {err}\n\nVersuche einen anderen Link.',
        'err_generic_e': '❌ Fehler: {e}',
        'err_music_not_found': '❌ Musik nicht erkannt.\n\n🔍 Songname eingeben:',
        'lyrics_search_prompt': '🎵 <b>Songtext / Suche</b>\n'
                                '\n'
                                'Gib eines der folgenden ein:\n'
                                '\n'
                                '🔤 <b>Songname</b> — zeigt den Text\n'
                                '📝 <b>3-4 Wörter</b> — findet den Original-Song\n'
                                '\n'
                                "<i>Beispiel: 'the club isn't the best place'</i>",
        'lyrics_loading': '📝 Songtext wird abgerufen...',
        'lyrics_not_found': '❌ Songtext nicht gefunden.',
        'sub_required': '⚠️ <b>Bitte abonniere unseren Kanal, um den Bot zu nutzen!</b>\n'
                        '\n'
                        '📢 {channel_name}\n'
                        '\n'
                        'Tippe nach dem Abonnieren auf <b>✅ Ich habe abonniert</b>.',
        'btn_join_channel': '📢 Kanal beitreten',
        'btn_joined': '✅ Ich habe abonniert',
        'sub_thanks': '✅ Danke! Du kannst den Bot jetzt nutzen.',
        'sub_not_yet': '❌ Du hast noch nicht abonniert!',
        'err_send_failed': '❌ Senden fehlgeschlagen.\n\n💡 Lade stattdessen das Audio herunter — das geht viel schneller!',
        'results_all': '🎵🎬 <b>Ergebnisse:</b>',
        'btn_search_other': '🔍 Andere suchen',
        'cancel': '❌ Abgebrochen.',
        'back': '🔙 Zurück',
        'welcome': '👋 Hallo! Ich bin ein Musik-Bot.\n'
                   '\n'
                   '🔗 Sende einen Link (YouTube, TikTok, Instagram...) und ich schicke dir das Audio (MP3).\n'
                   '🔍 Schreibe einen Songnamen und ich suche ihn.\n'
                   '🎤 Sende eine Sprachnachricht, Audio oder ein kurzes Video und ich erkenne den Song.',
        'recognize_prompt': '🎤 Sende einen Songausschnitt: Sprachnachricht, Audio oder kurzes Video (bis 20 MB).',
        'btn_audio': '🎵 Audio (MP3) herunterladen',
        'btn_recognize': '🎤 Musik erkennen',
        'btn_lyrics_inline': '📝 Songtext',
        'link_info': '🎵 <b>{title}</b>\n⏱ {dur}\n\nWas tun wir?',
        'recognized': '🎤 <b>Musik erkannt!</b>\n\n🎵 <b>{title}</b>\n👤 {artist}',
        'too_long': '⚠️ Das Audio ist zu lang (max. {max} Minuten).',
        'too_big': '⚠️ Die Datei überschreitet das Telegram-Limit (50 MB). Wähle ein kürzeres Audio.',
        'busy': '⏳ Deine vorherige Anfrage läuft noch, bitte warten.',
        'queue_full': '🚦 Der Bot ist gerade stark ausgelastet. Bitte versuche es in 1–2 Minuten erneut 🙏',
        'rate_limit': '⏳ Du hast das Stundenlimit erreicht ({limit}). Bitte versuche es später erneut.',
        'expired': '❌ Die Anfrage ist abgelaufen, bitte sende sie erneut.',
        'service_down': '⚠️ Der Erkennungsdienst ist vorübergehend nicht verfügbar. Versuche es gleich noch einmal.',
        'file_too_big_in': '⚠️ Datei zu groß! Sende eine unter 20 MB.',
        'btn_video': '🎬 Video (leicht, bis {h}p)',
        'downloading_video': '⏳ Video wird heruntergeladen...',
        'video_too_long': '⚠️ Das Video ist zu lang (max. {max} Minuten). Probiere stattdessen das Audio (MP3).',
        'ffmpeg_missing': '⚠️ Auf dem Server ist ffmpeg nicht installiert, daher ist diese Aktion gerade nicht verfügbar. Bitte informiere '
                          'den Administrator.',
        'uploading': '📤 Wird gesendet...',
        'job_resumed': '♻️ Der Server wurde neu gestartet — deine Anfrage wird automatisch fortgesetzt, bitte warten...',
        'job_lost': '⚠️ Entschuldigung, deine Anfrage konnte wegen eines Serverneustarts nicht abgeschlossen werden. Bitte sende sie '
                    'erneut.',
        'generic_error': '⚠️ Ein unerwarteter Fehler ist aufgetreten. Bitte versuche es gleich noch einmal.',
        'btn_find': '🎤 Erkennen & Text',
        'find_prompt': '🎤 <b>Musikerkennung & Songtext</b>\n'
                       '\n'
                       '• Sende einen Songausschnitt (Sprachnachricht, Audio oder kurzes Video, bis 20 MB) — ich erkenne ihn.\n'
                       '• Sende einen <b>Link</b> (YouTube, TikTok, Instagram...) — ich erkenne den Song.\n'
                       '• Oder schreibe den <b>Songnamen</b> / einen Textausschnitt — ich suche den Text.',
        'btn_complaint': '📝 Beschwerde',
        'complaint_prompt': '📝 <b>Beschwerde oder Vorschlag</b>\n'
                            '\n'
                            'Beschreibe das Problem. Du kannst Text, Screenshot, Video oder Sprachnachricht senden — es geht '
                            '<b>vollständig</b> an den Admin, die Antwort kommt hierher.\n'
                            '\n'
                            'Abbrechen: /cancel',
        'complaint_sent': '✅ Deine Beschwerde wurde an den Admin gesendet (Nr. {id}). Die Antwort kommt hierher.',
        'complaint_limit': '⏳ Du kannst höchstens {limit} Beschwerden pro Stunde senden. Bitte versuche es später.',
        'complaint_unavailable': '⚠️ Beschwerden werden derzeit nicht angenommen. Bitte versuche es später.',
        'complaint_reply': '📩 <b>Antwort des Admins</b> (Beschwerde Nr. {id}):\n\n{text}',
        'complaint_cancelled': '❌ Abgebrochen.'}}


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
