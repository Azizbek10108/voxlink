import asyncio
import logging
import os
import shutil
import sys

from aiohttp import web, ClientError
from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.session.middlewares.base import BaseRequestMiddleware
from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods import AnswerCallbackQuery

from config import BOT_TOKEN, PORT, ADMIN_IDS, DATABASE_URL, IS_SQLITE
from utils import blackbox
from database import init_db
from handlers import user, admin, errors
from middlewares.throttling import ThrottlingMiddleware, CallbackThrottlingMiddleware

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


class SafeAnswerCallback(BaseRequestMiddleware):
    """Eskirgan tugma bosishlari ("query is too old") handlerni yiqitmasin."""

    async def __call__(self, make_request, bot, method):
        try:
            return await make_request(bot, method)
        except TelegramBadRequest as e:
            text = str(e)
            if isinstance(method, AnswerCallbackQuery) and ("query is too old" in text or "query ID is invalid" in text):
                logger.info("Eskirgan callback javobi o'tkazib yuborildi")
                return True
            raise


async def start_web_server():
    """Render/Back4app kabi hostinglar veb-port kutadi; shuningdek tashqi 'uyg'otuvchi' (UptimeRobot) shu manzilga murojaat qiladi."""
    async def ok(_request):
        blackbox.note_health()          # qora quti: oxirgi sog'liq tekshiruvi vaqti
        return web.Response(text="OK")

    app = web.Application()
    app.router.add_get("/", ok)
    app.router.add_get("/health", ok)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    logger.info("🌐 Veb-port ochildi: %s", PORT)


async def run_polling_forever(dp: Dispatcher, bot: Bot, max_delay: int = 60):
    """Tarmoq uzilsa bot qulamaydi: aloqa tiklanguncha qayta urinadi (3 s -> 60 s)."""
    delay, first = 3, True
    while True:
        try:
            await bot.get_me()
            delay = 3
            skip, first = first, False
            await dp.start_polling(bot, skip_updates=skip)
            return
        except (TelegramNetworkError, ClientError, OSError, asyncio.TimeoutError) as e:
            logger.warning("⚠️ Telegram bilan aloqa uzildi (%s). %d s dan keyin qayta uriniladi...", type(e).__name__, delay)
            await asyncio.sleep(delay)
            delay = min(delay * 2, max_delay)


def preflight() -> None:
    """Ishga tushishdan oldin majburiy sozlamalarni tekshiradi va muammo bo'lsa ANIQ xabar bilan to'xtaydi."""
    problems = []
    if not BOT_TOKEN:
        problems.append("BOT_TOKEN topilmadi (@BotFather bergan token).")
    if problems:
        hint = ""
        if os.path.exists(".env.txt") and not os.path.exists(".env"):
            hint = "\n⚠️  Papkada '.env.txt' fayli bor — uning nomini '.env' ga o'zgartiring (Windows oxiriga .txt qo'shib qo'ygan)."
        elif not os.path.exists(".env"):
            hint = "\n⚠️  '.env' fayli topilmadi. Yaratish:  copy .env.example .env   (so'ng uni to'ldiring)"
        msg = ("\n❌ Bot ishga tushmadi — sozlama yetishmayapti:\n  • " + "\n  • ".join(problems) + hint +
               "\n\nQiymatlar .env faylida yoki hosting muhit o'zgaruvchilarida bo'lishi kerak (namuna: .env.example).\n")
        print(msg, file=sys.stderr, flush=True)
        raise SystemExit(1)
    if not ADMIN_IDS:
        logger.warning("ADMIN_IDS bo'sh — /admin hech kimga ochilmaydi. Botda /myid yozib ID'ingizni bilib, .env ga qo'shing.")


def setup_ffmpeg() -> None:
    """
    ffmpeg/ffprobe'ni topadi. Loyiha ichidagi 'bin' papkasi (bin/ffmpeg.exe, bin/ffprobe.exe) bo'lsa — avtomatik ishlatiladi.
    Topilmasa — nima qilish kerakligini aniq yozadi (MP3 yuklash ffmpeg'siz ishlamaydi).
    """
    bin_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bin")
    if os.path.isdir(bin_dir):
        os.environ["PATH"] = bin_dir + os.pathsep + os.environ.get("PATH", "")
    missing = [n for n in ("ffmpeg", "ffprobe") if not shutil.which(n)]
    if not missing:
        logger.info("✅ ffmpeg topildi")
        return
    logger.warning(
        "\n⚠️  %s topilmadi — MP3 yuklash ishlamaydi (video qisman ishlaydi).\n"
        "   Windows:  winget install Gyan.FFmpeg   — so'ng terminalni YOPIB, qaytadan oching.\n"
        "   Yoki ffmpeg.exe va ffprobe.exe fayllarini loyihadagi 'bin' papkaga tashlang.\n"
        "   Tekshirish:  ffmpeg -version   va   ffprobe -version",
        " va ".join(missing),
    )


def _db_error_message(err: Exception) -> str:
    from urllib.parse import urlsplit
    host = urlsplit(DATABASE_URL).hostname or "?"
    port = urlsplit(DATABASE_URL).port or 5432
    return (
        f"\n❌ Bazaga ulanib bo'lmadi: {type(err).__name__}: {str(err)[:200]}\n"
        f"   Manzil: {host}:{port}\n\n"
        "Nima qilish kerak:\n"
        f"  1) Tarmoq tekshiruvi (PowerShell):  Test-NetConnection {host} -Port {port}\n"
        "     'TcpTestSucceeded : False' chiqsa — internet provayderi/xavfsizlik devori shu portni to'sib qo'ygan\n"
        "     (VPN yoki telefon hotspot bilan urinib ko'ring).\n"
        "  2) DATABASE_URL to'g'riligini tekshiring (Neon'dagi 'Connection string' ni to'liq nusxalang).\n"
        "  3) Eng oddiy yo'l (o'z kompyuteringizda): .env dan DATABASE_URL qatorini o'chiring —\n"
        "     bot hech narsa o'rnatmasdan SQLite (voxlink.db) bilan ishlaydi.\n"
    )


async def main():
    preflight()
    setup_ffmpeg()
    from utils.downloader import has_cookies
    if has_cookies():
        logger.info("🍪 cookies fayli topildi (YouTube/Instagram uchun ishlatiladi)")
    else:
        logger.info("ℹ️ cookies fayli yo'q. YouTube serverda 'Sign in to confirm you're not a bot' desa — README_LITE.md dagi cookies bo'limiga qarang.")

    if PORT:
        await start_web_server()   # avval port — hosting "ishga tushdi" deb ko'rsin

    bot = Bot(token=BOT_TOKEN, session=AiohttpSession(timeout=180))
    bot.session.middleware(SafeAnswerCallback())

    dp = Dispatcher(storage=MemoryStorage())
    dp.message.middleware(ThrottlingMiddleware())
    dp.callback_query.middleware(CallbackThrottlingMiddleware())
    dp.include_router(admin.router)
    dp.include_router(user.router)
    dp.errors.register(errors.on_error)       # kutilmagan xatoda bot jim qolmasin

    try:
        await init_db()
    except Exception as e:  # noqa: BLE001
        print(_db_error_message(e), file=sys.stderr, flush=True)
        raise SystemExit(1)
    logger.info("✅ Baza ulandi (%s)", "SQLite: voxlink.db" if IS_SQLITE else "PostgreSQL")

    # Qora quti: oldingi nusxa nega to'xtaganini tahlil qiladi (kerak bo'lsa adminlarga xabar beradi) va holatni yozib boradi
    await blackbox.boot(bot, ADMIN_IDS)
    asyncio.create_task(blackbox.monitor_loop(user.active_jobs_summary))
    # Yetim (server qayta ishga tushganda yarim qolgan) yuklashlarni topib, avtomatik davom ettiradi
    asyncio.create_task(user.job_reaper_loop(bot))

    from utils.memstore import tmp_dir_setup, memory_cleanup_loop
    tmp = tmp_dir_setup()
    asyncio.create_task(memory_cleanup_loop([user.store], tmp))

    if os.environ.get("UPDATE_ON_START", "0") == "1":
        from utils.downloader import self_update_ytdlp

        async def _upd():
            ok, msg = await self_update_ytdlp()
            logger.info("Ishga tushganda yangilash: ok=%s %s", ok, msg)
        asyncio.create_task(_upd())

    logger.info("✅ VoxLink Lite ishga tushdi")
    try:
        await run_polling_forever(dp, bot)
        await blackbox.mark_graceful()      # polling toza to'xtadi (SIGTERM/Ctrl+C) — qora qutiga yozamiz
    except Exception as e:  # noqa: BLE001
        await blackbox.mark_crash(e)
        raise


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
