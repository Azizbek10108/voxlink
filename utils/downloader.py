import asyncio
import ipaddress
from urllib.parse import urlsplit
import sys
import importlib.util

# yt-dlp'ni aynan pip yangilaydigan o'sha Python orqali ishga tushiramiz.
# (PATH dagi boshqa/eski yt-dlp.exe ni ishlatib, "yangilanmadi" bo'lib qolmasligi uchun)
YTDLP = [sys.executable, "-m", "yt_dlp"] if importlib.util.find_spec("yt_dlp") else ["yt-dlp"]
import os
import json
import shutil
import signal
import tempfile
import time
import uuid
import re
import logging

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------
# Bir vaqtning o'zida qancha yuklab olish/konvertatsiya (ffmpeg, yt-dlp)
# ishga tushishi mumkinligini cheklaydi. Bu bo'lmasa, minglab foydalanuvchi
# bir vaqtda so'rov yuborsa, server bir zumda minglab og'ir jarayonni
# ishga tushirishga urinib, protsessor/xotira/disk to'lib, bot butunlay
# javob bermay qolishi (yoki qulashi) mumkin edi.
#
# Limitdan oshgan so'rovlar xato bermaydi — shunchaki navbatda biroz kutadi,
# oldingi yuklab olishlardan biri tugashi bilan avtomatik davom etadi.
# Raqamni serveringiz protsessor/xotira quvvatiga qarab
# oshirish/kamaytirish mumkin (kuchliroq serverda kattaroq son qo'ying).
# Bir vaqtda nechta yuklash/konvertatsiya ishlashi (.env: MAX_CONCURRENT_JOBS). Kichik serverda (2 GB RAM) 2-3 qo'ying.
# mp3 sifati: 0 (eng yaxshi, ~245 kbps) ... 9 (eng past). 5 ≈ 130 kbps: 40 daqiqalik audio ~40 MB,
# ya'ni Telegram bot orqali yuborish chegarasiga (50 MB) sig'adi.
AUDIO_QUALITY = os.environ.get("AUDIO_QUALITY", "5")
# Musiqa aniqlash (sekin serverlar uchun sozlanadi):
# Yengil video: eng yuqori balandlik (piksel). Qayta kodlash YO'Q, shuning uchun RAM/CPU deyarli o'zgarmaydi —
# oshadigan narsa fayl hajmi (yuklash/yuborish vaqti) va Telegram'ning 50 MB chegarasi. Hajm sig'masa, avtomatik past sifatga tushadi.
try:
    VIDEO_MAX_HEIGHT = int(os.environ.get("VIDEO_MAX_HEIGHT", "480"))
except ValueError:
    VIDEO_MAX_HEIGHT = 480
if VIDEO_MAX_HEIGHT not in (240, 360, 480, 720, 1080):
    VIDEO_MAX_HEIGHT = 480
SHAZAM_TIMEOUT = int(os.environ.get("SHAZAM_TIMEOUT", "120"))              # bitta aniqlash uchun maksimal vaqt (soniya)
SHAZAM_CLIP_SECONDS = int(os.environ.get("SHAZAM_CLIP_SECONDS", "20"))     # audio shu uzunlikka kesiladi (0 = kesmaslik)
MAX_CONCURRENT_JOBS = max(1, int(os.environ.get("MAX_CONCURRENT_JOBS", "1")))
# MUHIM (xotira): har bir og'ir jarayon (yt-dlp + Deno, ffmpeg, Shazam ishchisi) alohida 100-250 MB oladi.
# Avval yuklash, ma'lumot olish va Shazam uchun ALOHIDA navbatlar bor edi, shuning uchun MAX_CONCURRENT_JOBS=1 bo'lsa ham
# ular bir vaqtda ishlab, 512 MB dan oshib ketardi (OOM). Endi hammasi BITTA umumiy navbatdan o'tadi.
class _CountedSem:
    """asyncio.Semaphore + hisoblagichlar: nechta ish bajarilyapti (running) va nechtasi NAVBATDA (waiting).
    Navbat uzunligini bilish kerak: ko'p odam kirganda yangi so'rovlarni xotira to'lib qulashidan OLDIN muloyim rad etamiz."""

    def __init__(self, n: int):
        self._sem = asyncio.Semaphore(n)
        self.waiting = 0
        self.running = 0

    async def acquire(self):
        self.waiting += 1
        try:
            await self._sem.acquire()
        finally:
            self.waiting -= 1
        self.running += 1

    def release(self):
        self.running -= 1
        self._sem.release()

    async def __aenter__(self):
        await self.acquire()
        return self

    async def __aexit__(self, *exc):
        self.release()
        return False


_heavy_semaphore = _CountedSem(MAX_CONCURRENT_JOBS)


def queue_waiting() -> int:
    """Og'ir ish (yuklash/aniqlash) uchun navbatda kutayotganlar soni."""
    return _heavy_semaphore.waiting


def queue_running() -> int:
    return _heavy_semaphore.running
_download_semaphore = _heavy_semaphore
# Havola ma'lumotini olish va qidiruv ham yt-dlp ishga tushiradi — sekin serverda ular parallel ishlasa hammasi
# sekinlashib, vaqt chegarasiga uriladi. Shuning uchun ular NAVBAT bilan ishlaydi (vaqt chegarasi faqat ishlash vaqtiga tegishli).
_info_semaphore = _heavy_semaphore                       # havola ma'lumoti (yt-dlp + Deno) — og'ir
_search_semaphore = asyncio.Semaphore(1)                 # qidiruv (--flat-playlist, Deno'siz) — yengilroq, alohida
# Tashqi jarayonlar (yt-dlp, ffmpeg, deno) PASTROQ ustuvorlik bilan ishlaydi: sekin serverda ular protsessorni
# to'liq egallasa, botning o'zi (va /health javobi) qotib qoladi. nice 10 — botga doim birinchi navbat beriladi.
CHILD_NICE = int(os.environ.get("CHILD_NICE", "10"))
# Ixtiyoriy: Deno (YouTube himoyasini yechuvchi) uchun xotira (heap) chegarasi, MB. 0 = cheklovsiz (standart).
# Server xotira yetishmasligidan o'lsa sinab ko'ring (masalan 192). Juda past qiymat YouTube'ni buzishi mumkin.
DENO_HEAP_MB = int(os.environ.get("DENO_HEAP_MB", "192"))   # 192 = standart (512 MB serverda Deno cheksiz xotira olib OOM keltirardi). 0 = cheklovsiz
# ===== XOTIRA QO'RIQCHISI =====
# Hosting konteyner xotirasi limitdan oshsa BUTUN botni o'ldiradi (OOM). Shuning uchun og'ir jarayon (yt-dlp/Deno/ffmpeg)
# ishlayotganda xotirani tez-tez kuzatamiz: limitning MEM_KILL ulushidan oshsa — faqat O'SHA jarayonni o'ldiramiz,
# bot esa tirik qoladi va foydalanuvchiga "keyinroq urinib ko'ring" deydi. 0 = o'chirilgan.
MEM_KILL = float(os.environ.get("MEM_KILL", "0.92"))            # konteyner xotirasi shu ulushdan oshsa
MEM_KILL_RSS = float(os.environ.get("MEM_KILL_RSS", "0.70"))    # VA jarayonlarning haqiqiy xotirasi shu ulushdan oshsa (kesh tufayli yolg'on ishga tushmasligi uchun)
MEM_POLL = float(os.environ.get("MEM_POLL", "0.25"))            # tekshirish oralig'i, soniya
MEMORY_GUARD_TEXT = "Server xotirasi vaqtincha yetmadi — 1–2 daqiqadan keyin qayta urinib ko'ring."


class MemoryGuardError(Exception):
    """Xotira limitiga yaqinlashgani uchun og'ir jarayon to'xtatildi (bot esa tirik)."""


def is_memory_guard_error(text) -> bool:
    return MEMORY_GUARD_TEXT in str(text or "")
INFO_TIMEOUT = int(os.environ.get("INFO_TIMEOUT", "90"))            # havola ma'lumoti (soniya)
SEARCH_TIMEOUT = int(os.environ.get("SEARCH_TIMEOUT", "60"))        # qidiruv (soniya)
DOWNLOAD_TIMEOUT = int(os.environ.get("DOWNLOAD_TIMEOUT", "420"))   # audio/video yuklash (soniya)


def is_url(text: str) -> bool:
    return extract_url(text) is not None


def extract_url(text: str) -> str:
    """
    Matn ichidan (istalgan joyidan) http(s) linkni topib qaytaradi.
    Bu — Pinterest/Likee/Instagram kabi ilovalar linkni matn bilan birga
    ulashganda ("Take a look! https://pin.it/...") ham to'g'ri ishlashi uchun kerak.
    """
    match = re.search(r'https?://\S+', text)
    if match:
        return match.group(0).rstrip('.,!?)"\'')
    return None


def is_valid_url(url: str) -> bool:
    """
    Istalgan http(s) link qabul qilinadi — yt-dlp minglab platformani
    qo'llab-quvvatlaydi, shuning uchun whitelist bilan cheklamaymiz.
    Yuklab bo'lmasa, download funksiyasining o'zi tushunarli xato qaytaradi.
    """
    return url.startswith("http://") or url.startswith("https://")


async def is_public_url(url: str) -> bool:
    """SSRF himoyasi: localhost va ichki tarmoq manzillarini rad etadi."""
    try:
        host = urlsplit(url).hostname
        if not host:
            return False
        infos = await asyncio.get_running_loop().getaddrinfo(host, None)
        return all(ipaddress.ip_address(i[4][0].split("%")[0]).is_global for i in infos)
    except (OSError, ValueError):
        return False


def _kill_tree(proc) -> None:
    """Jarayonni VA uning bolalarini (yt-dlp -> deno, ffmpeg) o'ldiradi."""
    try:
        if os.name == "posix":
            os.killpg(proc.pid, signal.SIGKILL)      # start_new_session bilan ishga tushirilgan — pid == guruh raqami
        else:
            proc.kill()
    except (ProcessLookupError, PermissionError, OSError):
        try:
            proc.kill()
        except Exception:
            pass


async def _mem_watchdog() -> tuple:
    """Xotira xavfli darajaga yetgunicha kutadi va (o'lchov_MB, limit_MB) qaytaradi. Limit noma'lum bo'lsa — cheksiz kutadi.
    Asosiy o'lchov: QAYTA TIKLANMAYDIGAN xotira (anon + tmpfs + yadro) — hosting aynan shu tugaganda o'ldiradi; kesh hisobga olinmaydi.
    Zaxira (cgroup kengaytirilgan ma'lumot bermasa): konteyner ishlatilishi 97% dan oshsa VA jarayonlarning haqiqiy xotirasi baland bo'lsa."""
    from utils import mem
    while True:
        await asyncio.sleep(MEM_POLL)
        try:
            snap = mem.memory_snapshot()
            used, lim = snap.get("used_mb"), snap.get("limit_mb")
            if not lim or int(lim) <= 0:
                continue
            lim = int(lim)
            unrec = mem.memory_unreclaimable_mb()
            if unrec is not None:
                if unrec >= lim * MEM_KILL:
                    return unrec, lim
            elif used and used >= lim * 0.97:
                rss = mem.tree_rss_mb() or used
                if rss >= lim * MEM_KILL_RSS:
                    return used, lim
        except Exception:  # noqa: BLE001
            pass


async def _run_proc(cmd: list, timeout: float, env: dict = None) -> tuple:
    """
    Tashqi jarayonni ishga tushiradi va (returncode, stdout, stderr) qaytaradi.
    Vaqt tugasa, bekor qilinsa yoki XOTIRA to'lib borsa — jarayon (va bolalari) o'ldiriladi.
    Xotira to'lsa MemoryGuardError ko'tariladi: bot qulamaydi, faqat shu bitta ish to'xtaydi.
    """
    kwargs = {"stdout": asyncio.subprocess.PIPE, "stderr": asyncio.subprocess.PIPE}
    if os.name == "posix" and CHILD_NICE > 0 and shutil.which("nice"):
        cmd = ["nice", "-n", str(CHILD_NICE), *cmd]          # nice jarayonni o'rniga o'zi ishga tushiradi (PID o'zgarmaydi)
    if DENO_HEAP_MB > 0:
        env = {**(env if env is not None else os.environ), "DENO_V8_FLAGS": f"--max-old-space-size={DENO_HEAP_MB}"}
    if env is not None:
        kwargs["env"] = env
    if os.name == "posix":
        kwargs["start_new_session"] = True
    proc = await asyncio.create_subprocess_exec(*cmd, **kwargs)
    comm = asyncio.ensure_future(proc.communicate())
    guard = asyncio.ensure_future(_mem_watchdog()) if (MEM_KILL > 0 and os.name == "posix") else None
    try:
        waiting = {comm} | ({guard} if guard else set())
        done, _pending = await asyncio.wait(waiting, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
        if comm in done:
            stdout, stderr = comm.result()
            return proc.returncode, stdout, stderr
        if guard is not None and guard in done:
            used, lim = guard.result()
            try:
                from utils import mem
                detail = mem.memory_detail()
            except Exception:  # noqa: BLE001
                detail = ""
            logger.warning("XOTIRA QO'RIQCHISI: %s/%s MB — jarayon to'xtatildi: %s || taqsimot: %s",
                           used, lim, " ".join(cmd[:6])[:100], detail)
            raise MemoryGuardError(MEMORY_GUARD_TEXT)
        raise asyncio.TimeoutError()
    except BaseException:                      # TimeoutError, CancelledError, MemoryGuardError va h.k.
        _kill_tree(proc)
        try:
            await asyncio.wait_for(proc.wait(), timeout=5)
        except Exception:
            pass
        raise
    finally:
        for task in (comm, guard):
            if task is not None and not task.done():
                task.cancel()
        await asyncio.gather(*(t for t in (comm, guard) if t is not None), return_exceptions=True)


async def search_media(query: str, limit: int = 5) -> list:
    try:
        cmd = [*YTDLP, f"ytsearch{limit}:{query}", "--dump-json", "--no-download", "--flat-playlist"]
        async with _search_semaphore:
            _rc, stdout, _ = await _run_proc(cmd, SEARCH_TIMEOUT)
        results = []
        if stdout:
            for line in stdout.decode().strip().split('\n'):
                if line:
                    try:
                        data = json.loads(line)
                        results.append({
                            "id": data.get("id"),
                            "title": data.get("title", "Noma'lum"),
                            "duration": data.get("duration", 0),
                            "url": f"https://www.youtube.com/watch?v={data.get('id')}",
                            "thumbnail": data.get("thumbnail"),
                            "uploader": data.get("uploader", ""),
                        })
                    except:
                        pass
        return results
    except:
        return []


def _write_clean_cookies(src: str, dst: str) -> None:
    """
    Cookies faylini yt-dlp talab qilgan Netscape formatiga keltirib yozadi:
      • yangi qator belgisi LF (Windows'dan kelgan CRLF Linux'da "HTTP Error 400" beradi)
      • BOM olib tashlanadi
      • birinchi qator '# Netscape HTTP Cookie File' bo'lmasa — qo'shiladi
      • veb-formaga qo'yilganda TAB'lar bo'sh joyga aylanib qolgan bo'lsa — qayta TAB'ga o'giriladi
    """
    with open(src, "rb") as f:
        raw = f.read().decode("utf-8-sig", errors="ignore")
    lines = raw.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out = []
    for ln in lines:
        if not ln.strip():
            continue
        if re.match(r"^\s*#?\s*(Netscape )?HTTP Cookie File\s*$", ln, re.I):
            continue                                   # sarlavha ('#' tushib qolgan bo'lsa ham) — pastda to'g'ri qo'shiladi
        if not ln.startswith("#") and "\t" not in ln:
            parts = ln.split(None, 6)                 # domen, flag, yo'l, secure, muddat, nom, qiymat
            if len(parts) == 7:
                ln = "\t".join(parts)
        out.append(ln.rstrip())
    out.insert(0, "# Netscape HTTP Cookie File")
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")


def _cookies_file():
    """
    Cookies faylini topadi va yt-dlp uchun YOZISH MUMKIN bo'lgan vaqtinchalik nusxasini qaytaradi (yo'q bo'lsa — None).
    Qidirish tartibi: COOKIES_FILE muhit o'zgaruvchisi -> /etc/secrets/cookies.txt (Render "Secret Files") -> ./cookies.txt.
    Nusxa kerak: yt-dlp cookies faylini oxirida qayta yozadi, /etc/secrets esa faqat o'qish uchun.
    Har chaqiruvga alohida nusxa — parallel jarayonlar bir-birining faylini buzmasligi uchun.
    """
    src = None
    for cand in (os.environ.get("COOKIES_FILE", "").strip(), "/etc/secrets/cookies.txt", "cookies.txt"):
        try:
            if cand and os.path.isfile(cand) and os.path.getsize(cand) > 0:
                src = cand
                break
        except OSError:
            continue
    if not src:
        return None
    tmp_root = tempfile.gettempdir()
    try:
        now = time.time()
        for f in os.listdir(tmp_root):                       # eskirgan nusxalarni tozalash (30 daqiqadan eski)
            if f.startswith("ytdlp_cookies_"):
                fp = os.path.join(tmp_root, f)
                if now - os.path.getmtime(fp) > 1800:
                    os.remove(fp)
    except Exception:
        pass
    try:
        dst = os.path.join(tmp_root, f"ytdlp_cookies_{uuid.uuid4().hex}.txt")
        _write_clean_cookies(src, dst)
        return dst
    except Exception:
        return src


def has_cookies() -> bool:
    """Cookies fayli bormi (ishga tushganda logga yozish uchun)."""
    for cand in (os.environ.get("COOKIES_FILE", "").strip(), "/etc/secrets/cookies.txt", "cookies.txt"):
        try:
            if cand and os.path.isfile(cand) and os.path.getsize(cand) > 0:
                return True
        except OSError:
            continue
    return False


def _ytdlp_common_args(with_cookies: bool = True) -> list:
    """Hamma yt-dlp chaqiruvlari uchun umumiy bayroqlar: JS challenge yechuvchi, proksi (bo'lsa), cookies (bo'lsa)."""
    args = ["--remote-components", "ejs:github", "--extractor-retries", "2", "--socket-timeout", "20"]
    proxy = os.environ.get("YTDLP_PROXY", "").strip()
    if proxy:
        args += ["--proxy", proxy]
    ck = _cookies_file() if with_cookies else None
    if ck:
        args += ["--cookies", ck]
    return args


# Format ro'yxati olinmasa (xato bo'lsa) — yashirin 1080p gacha QISQARTIRMAYMIZ: yuqoridan pastga to'liq ro'yxat.
# (Tanlangan sifat mavjud bo'lmasa, yuklash o'zi eng yaqin pastini oladi — shuning uchun xavfsiz.)


def _ytdlp_install_cmd() -> list:
    """
    YTDLP_CHANNEL=nightly (standart) -> pip'dagi dev/nightly build (--pre): YouTube o'zgarganda
    tuzatishlar BIRINCHI shu yerda chiqadi, stable esa kunlar/haftalar kechikadi.
    YTDLP_CHANNEL=stable -> faqat barqaror reliz.
    """
    channel = os.environ.get("YTDLP_CHANNEL", "nightly").strip().lower()
    cmd = [sys.executable, "-m", "pip", "install", "--upgrade"]
    if channel != "stable":
        cmd.append("--pre")
    cmd.append("yt-dlp[default]")  # [default] — JS challenge yechuvchi (yt-dlp-ejs) va boshqalar bilan
    return cmd


# Yangilash vaqtida Shazam ishchilari to'xtab turadi (Windows'da ishlayotgan .pyd faylni almashtirib bo'lmaydi)
_shazam_active = 0
_updating = False


async def _pip(args: list, timeout: int = 180) -> tuple:
    # PIP_BREAK_SYSTEM_PACKAGES: Ubuntu/Debian tizim Python'ida (PEP 668) pip "externally-managed-environment"
    # xatosi bilan yangilashni rad etadi — shu o'zgaruvchi bilan yangilash baribir ishlaydi.
    env = {**os.environ, "PIP_BREAK_SYSTEM_PACKAGES": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1", "PIP_NO_INPUT": "1"}
    code, out, err = await _run_proc([sys.executable, "-m", "pip", *args], timeout, env=env)
    return code, out.decode(errors="ignore"), err.decode(errors="ignore")


def _pkg_version(name: str):
    try:
        from importlib import metadata
        importlib.invalidate_caches()
        return metadata.version(name)
    except Exception:
        return None


async def _smoke_test(check_shazam: bool) -> bool:
    """Yangilangandan keyin ishlashini tekshiradi: yt-dlp versiya beradimi, shazamio import bo'ladimi."""
    async def run(cmd):
        code, out, _ = await _run_proc(cmd, 60)
        return code, out.decode(errors="ignore")
    try:
        code, out = await run([*YTDLP, "--version"])
        if code != 0 or not out.strip():
            return False
        if check_shazam:
            code, _ = await run([sys.executable, "-c", "import shazamio"])
            if code != 0:
                return False
        return True
    except Exception:
        return False


async def self_update_ytdlp(ytdlp: bool = True, shazam: bool = True) -> tuple:
    """
    yt-dlp (standart: nightly) va/yoki shazamio'ni bot ISHLAB TURGANDA yangilaydi — qayta ishga tushirish shart emas
    (ikkalasi ham alohida jarayonda chaqiriladi). Yangilangandan keyin sinov (smoke-test) o'tkaziladi;
    sinovdan o'tmasa — avvalgi ishlaydigan versiyalarga QAYTARILADI.
    Qaytaradi: (muvaffaqiyatli: bool, xabar: str). Xabarda "Successfully installed" bo'lsa — versiya o'zgargan.
    """
    global _updating
    if _updating:
        return False, "Yangilash allaqachon ketmoqda, kuting."
    before = {"yt-dlp": _pkg_version("yt-dlp"), "shazamio": _pkg_version("shazamio")}
    _updating = True
    try:
        if shazam:
            # ishlayotgan Shazam ishchilari tugashini kutamiz (ko'pi bilan 90 s)
            for _ in range(90):
                if _shazam_active == 0:
                    break
                await asyncio.sleep(1)

        if ytdlp:
            code, _, err = await _pip(_ytdlp_install_cmd()[3:])      # [3:] -> "install --upgrade [--pre] yt-dlp[default]"
            if code != 0:
                return False, err.strip()[-300:]
        if shazam:
            code, _, err = await _pip(["install", "--upgrade", "shazamio"])  # shazamio — faqat barqaror reliz
            if code != 0:
                logger.warning("shazamio yangilanmadi: %s", err.strip()[-200:])
                if not ytdlp:
                    return False, err.strip()[-300:]

        after = {"yt-dlp": _pkg_version("yt-dlp"), "shazamio": _pkg_version("shazamio")}
        if not await _smoke_test(check_shazam=shazam):
            pins = []
            for pkg, ver in before.items():
                if ver and after.get(pkg) != ver:
                    pins.append(f"yt-dlp[default]=={ver}" if pkg == "yt-dlp" else f"{pkg}=={ver}")
            if pins:
                await _pip(["install", *pins])
            logger.error("Yangilash sinovdan o'tmadi — eski versiyaga qaytarildi: %s", pins)
            return False, f"Yangilash sinovdan o'tmadi, eski versiyaga qaytarildi: {', '.join(pins) or 'yo`q'}"

        changed = [f"{p} {before[p] or '-'} -> {after[p]}" for p in after if after[p] and after[p] != before[p]]
        if changed:
            return True, "Successfully installed " + ", ".join(changed)
        return True, "Allaqachon so'nggi versiya."
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
    finally:
        _updating = False


# ===== YouTube/Instagram o'zgarganda O'ZINI TUZATISH =====
_SITE_BREAK_MARKERS = (
    "sign in to confirm", "not a bot", "challenge", "nsig", "signature", "po token",
    "unable to extract", "player response", "requested format is not available",
    "no video formats", "only images are available", "http error 403", "http error 400",
    "http error 429", "login required", "empty media response", "unsupported url",
)
_HEAL_COOLDOWN_S = 20 * 60
_heal_lock = asyncio.Lock()
_last_heal = 0.0


def _looks_like_site_break(text: str) -> bool:
    t = (text or "").lower()
    return any(m in t for m in _SITE_BREAK_MARKERS)


async def heal_ytdlp() -> bool:
    """
    Saytlar (YouTube/Instagram) o'zgargandek ko'ringan xato chiqsa — yt-dlp'ni darhol yangilaydi
    (20 daqiqada ko'pi bilan bir marta). True qaytaradi FAQAT haqiqatan yangi versiya o'rnatilgan bo'lsa
    (shunda so'rovni qayta urinish mantiqli).
    """
    global _last_heal
    import time
    async with _heal_lock:
        if time.time() - _last_heal < _HEAL_COOLDOWN_S:
            return False
        _last_heal = time.time()
        ok, msg = await self_update_ytdlp()
        logger.warning("heal_ytdlp: ok=%s msg=%s", ok, msg)
        return bool(ok and "Successfully installed" in msg)


def auto_heal(func):
    """(None, xato) qaytaradigan yuklash funksiyalarini o'rab oladi: sayt o'zgarganga o'xshasa —
    yt-dlp'ni yangilab, so'rovni BIR marta qayta bajaradi."""
    import functools

    @functools.wraps(func)
    async def wrapper(*args, **kwargs):
        res = await func(*args, **kwargs)
        if (os.environ.get("AUTO_HEAL", "0") == "1"
                and isinstance(res, tuple) and len(res) >= 2 and res[0] is None
                and _looks_like_site_break(str(res[1]))):
            if await heal_ytdlp():
                res = await func(*args, **kwargs)
        return res
    return wrapper


@auto_heal
async def download_audio_snippet(url: str, seconds: int = 60) -> tuple:
    """
    Musiqa aniqlash (Shazam) yoki o'yin uchun — butun audioni emas, faqat
    boshidan bir necha soniyasini yuklab oladi. Bu uzun videolarda
    (masalan 1 soatlik) jarayon "qotib qolgandek" ko'rinishining oldini oladi.
    """
    try:
        async with _download_semaphore:
            tmpdir = tempfile.mkdtemp()
            output_template = os.path.join(tmpdir, "snippet.%(ext)s")
            cmd = [
                *YTDLP, "--no-progress", "-x",
                "--audio-format", "mp3",
                "--audio-quality", "5",
                "--output", output_template,
                "--no-playlist",
                "--download-sections", f"*0-{seconds}",
                "--force-keyframes-at-cuts",
                "--extractor-retries", "2",
                "--fragment-retries", "2",
                "--retry-sleep", "3",
                *_ytdlp_common_args(),
                url
            ]
            rc, stdout, stderr = await _run_proc(cmd, 90)
            if rc == 0:
                files = os.listdir(tmpdir)
                if files:
                    file_path = os.path.join(tmpdir, files[0])
                    return file_path, os.path.splitext(files[0])[0]
            err_text = stderr.decode(errors="ignore").strip().splitlines()
            err_last = err_text[-1] if err_text else "noma'lum xato"
            return None, f"Yuklab bo'lmadi: {err_last[:200]}"
    except asyncio.TimeoutError:
        return None, "Vaqt tugadi (90s)."
    except Exception as e:
        return None, str(e)


@auto_heal
async def download_audio(url: str, fmt: str = "mp3", info_json: str = None, max_duration: int = None) -> tuple:
    try:
        async with _download_semaphore:
            tmpdir = tempfile.mkdtemp()
            output_template = os.path.join(tmpdir, "%(title)s.%(ext)s")
            # Cookies fayli bormi tekshirish
            ck = _cookies_file()
            cookies_args = ["--cookies", ck] if ck else []

            base_cmd = [
                *YTDLP, "--no-progress", "-x",
                # m4a tanlansa: tayyor AAC (m4a) oqim olinadi va QAYTA KODLANMAYDI — mp3 ga o'tkazishdan ancha yengil
                *(["-f", "ba[ext=m4a]/ba"] if fmt == "m4a" else []),
                # davomiylik chegarasi: ma'lumot oldindan olinmagan bo'lsa ham juda uzun audio yuklanmaydi (davomiylik noma'lum bo'lsa o'tkaziladi)
                *(["--match-filter", f"duration<=?{int(max_duration)}"] if max_duration else []),
                "--audio-format", fmt,
                "--audio-quality", AUDIO_QUALITY,
                "--output", output_template,
                "--restrict-filenames",
                "--trim-filenames", "100",
                "--no-playlist",
                "--concurrent-fragments", "5",
                "--buffer-size", "16K",
                "--extractor-retries", "3",
                "--fragment-retries", "3",
                "--retry-sleep", "5",
                "--remote-components", "ejs:github",
                "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                *cookies_args,
                *(["--proxy", os.environ["YTDLP_PROXY"].strip()] if os.environ.get("YTDLP_PROXY", "").strip() else []),
            ]
            use_json = bool(info_json and os.path.exists(info_json))
            cmd = base_cmd + (["--load-info-json", info_json] if use_json else [url])

            # YouTube tomonidan vaqti-vaqti bilan chiqadigan "403 Forbidden"
            # xatosi ko'pincha VAQTINCHALIK bo'ladi — hech narsa o'zgartirmasdan
            # qayta urinilsa, ko'pincha muvaffaqiyatli o'tadi. Shuning uchun
            # aynan shu xato uchun avtomatik 2 marta qayta urinamiz.
            last_err = "noma'lum xato"
            for attempt in range(4):
                rc, stdout, stderr = await _run_proc(cmd, DOWNLOAD_TIMEOUT)
                if rc == 0:
                    files = os.listdir(tmpdir)
                    if files:
                        file_path = os.path.join(tmpdir, files[0])
                        return file_path, os.path.splitext(files[0])[0]
                    if "does not pass filter" in (stdout + stderr).decode(errors="ignore"):
                        return None, "TOO_LONG"
                err_text = stderr.decode(errors="ignore").strip().splitlines()
                last_err = err_text[-1] if err_text else "noma'lum xato"
                if use_json:
                    # saqlangan ma'lumot ishlamadi (havola muddati o'tgan bo'lishi mumkin) — havolaning o'zi bilan qayta urinamiz
                    logger.info("load-info-json ishlamadi, havola bilan qayta uriniladi: %s", last_err[:120])
                    use_json = False
                    cmd = base_cmd + [url]
                    continue
                if "403" in last_err and attempt < 3:
                    await asyncio.sleep(3)
                    continue
                break
            return None, f"Yuklab bo'lmadi: {last_err[:200]}"
    except asyncio.TimeoutError:
        return None, "Vaqt tugadi."
    except Exception as e:
        return None, f"Xatolik: {e}"


# ===== Qidiruv natijasidan ENG MOS videoni tanlash =====
_BAD_WORDS = (
    "remix", "cover", "slowed", "sped up", "speed up", "nightcore", "8d", "reverb",
    "karaoke", "instrumental", "live", "reaction", "tutorial", "lesson", "mashup",
    "bass boosted", "bassboost", "piano version", "acoustic", "shorts", "#shorts",
)


def _tokens(text: str) -> set:
    return {w for w in re.findall(r"\w+", (text or "").lower(), flags=re.UNICODE) if len(w) >= 2}


def pick_best_result(query: str, results: list):
    """
    ytsearch tartibi o'zgarsa ham to'g'ri trekni tanlaydi (avval doim results[0] olinardi).
    Ball: nom/ijrochi so'zlari mosligi + davomiylik (shorts/uzun mixlar jarima) +
    "remix/cover/slowed" kabi so'zlar (so'rovda bo'lmasa jarima) + rasmiy kanal bonusi.
    """
    if not results:
        return None
    q_tokens = _tokens(query)
    q_low = (query or "").lower()
    best, best_score = None, float("-inf")
    for idx, r in enumerate(results):
        title = (r.get("title") or "")
        t_low = title.lower()
        score = 0.0
        if q_tokens:
            score += 10.0 * len(q_tokens & _tokens(title + " " + (r.get("uploader") or ""))) / len(q_tokens)
        for bad in _BAD_WORDS:
            if bad in t_low and bad not in q_low:
                score -= 5.0
        dur = r.get("duration") or 0
        if dur:
            if 90 <= dur <= 480:
                score += 2.0
            elif dur < 45 or dur > 720:
                score -= 4.0
        up = (r.get("uploader") or "").lower()
        if "- topic" in up or "vevo" in up or "official" in up:
            score += 2.0
        score -= 0.1 * idx  # teng bo'lsa — YouTube tartibi
        if score > best_score:
            best, best_score = r, score
    return best


_shazam_sem = _heavy_semaphore   # bir vaqtda ishlaydigan Shazam jarayonlari
_SHAZAM_WORKER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shazam_worker.py")


async def _make_clip(path: str) -> tuple:
    """
    Aniqlash uchun audioni qisqa bo'lakka (SHAZAM_CLIP_SECONDS) kesadi — Shazam uchun bir necha soniya yetarli,
    uzun fayl esa sekin serverda protsessorni ortiqcha band qiladi. ffmpeg yo'q yoki xato bo'lsa — asl fayl qaytadi.
    Qaytaradi: (yo'l, kesilgan_fayl_mi)
    """
    if SHAZAM_CLIP_SECONDS <= 0 or not shutil.which("ffmpeg"):
        return path, False
    out = os.path.join(os.path.dirname(path) or tempfile.gettempdir(), f"clip_{uuid.uuid4().hex[:8]}.wav")
    try:
        rc, _, _ = await _run_proc(
            ["ffmpeg", "-y", "-v", "error", "-i", path, "-t", str(SHAZAM_CLIP_SECONDS),
             "-vn", "-ac", "1", "-ar", "44100", "-f", "wav", out], 60)
        if rc == 0 and os.path.exists(out) and os.path.getsize(out) > 2000:
            return out, True
    except Exception as e:  # noqa: BLE001
        logger.warning("audio kesish xatosi: %s", e)
    try:
        os.remove(out)
    except OSError:
        pass
    return path, False


async def _recognize_shazam(audio_path: str) -> dict:
    """
    1-usul: shazamio — ALOHIDA jarayonda (shazam_worker.py). Shunday bo'lgani uchun:
    kutubxona yangilansa bot qayta yonmasdan ishlatiladi, buzilsa bot qulamaydi.
    Qaytaradi: {"found": True,...} | {"found": False} (topilmadi) | {"found": False, "error": ...} (texnik nosozlik)
    """
    global _shazam_active
    if _updating:
        return {"found": False, "skipped": True}
    await _shazam_sem.acquire()
    _shazam_active += 1
    try:
        clip_path, is_clip = await _make_clip(audio_path)
        try:
            proc = await asyncio.create_subprocess_exec(
                sys.executable, _SHAZAM_WORKER, clip_path,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            try:
                out, err = await asyncio.wait_for(proc.communicate(), timeout=SHAZAM_TIMEOUT)
            except asyncio.TimeoutError:
                proc.kill()
                logger.warning("[Shazam] %d soniyada javob bermadi (server sekin bo'lishi mumkin)", SHAZAM_TIMEOUT)
                return {"found": False, "error": "vaqt tugadi", "timeout": True}
        finally:
            if is_clip:
                try:
                    os.remove(clip_path)
                except OSError:
                    pass
        lines = [l for l in out.decode(errors="ignore").splitlines() if l.strip().startswith("{")]
        if not lines:
            return {"found": False, "error": "ishchi javob bermadi: " + err.decode(errors="ignore")[-150:]}
        data = json.loads(lines[-1])
        if data.get("error"):
            logger.warning("[Shazam] XATOLIK: %s", data["error"])
            return {"found": False, "error": data["error"]}
        if data.get("found"):
            return {
                "title": data.get("title", ""),
                "artist": data.get("artist", ""),
                "full_title": f"{data.get('artist', '')} - {data.get('title', '')}",
                "cover": data.get("cover", ""),
                "found": True,
                "source": "shazam",
            }
        logger.info("[Shazam] Moslik topilmadi")
        return {"found": False}
    except Exception as e:
        logger.warning("[Shazam] XATOLIK: %s: %s", type(e).__name__, e)
        return {"found": False, "error": f"{type(e).__name__}: {e}"}
    finally:
        _shazam_active -= 1
        _shazam_sem.release()


async def _recognize_acrcloud(audio_path: str) -> dict:
    """2-usul: ACRCloud (rasmiy xizmat, config.py'da kalitlar bo'lishi kerak)."""
    try:
        from utils.recognizer import recognize_video
        res = await recognize_video(audio_path)
        if res and res.get("found") and res.get("title"):
            artist = res.get("artist", "")
            title = res.get("title", "")
            return {
                "title": title,
                "artist": artist,
                "full_title": f"{artist} - {title}" if artist else title,
                "cover": "",
                "found": True,
                "source": "acrcloud",
            }
        if res and res.get("error") and "sozlanmagan" in str(res.get("error")):
            return {"found": False, "skipped": True}
        if res and res.get("reason") in ("ffmpeg_missing", "ffmpeg_failed", "api_error", "exception"):
            logger.warning("[ACRCloud] texnik xato: %s", res.get("error"))
            return {"found": False, "error": str(res.get("error"))}
        logger.info("[ACRCloud] Moslik topilmadi: %s", str(res)[:200])
    except Exception as e:
        logger.warning("[ACRCloud] XATOLIK: %s: %s", type(e).__name__, e)
        return {"found": False, "error": f"{type(e).__name__}: {e}"}
    return {"found": False}


async def _recognize_audd(audio_path: str) -> dict:
    """3-usul (ixtiyoriy): AudD. config.py'da AUDD_TOKEN bo'lsagina ishlaydi."""
    try:
        import config as _cfg
        token = getattr(_cfg, "AUDD_TOKEN", "")
        if not token:
            return {"found": False, "skipped": True}
        import aiohttp
        form = aiohttp.FormData()
        form.add_field("api_token", token)
        with open(audio_path, "rb") as f:
            audio_bytes = f.read()
        form.add_field("file", audio_bytes, filename="audio.mp3")
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=40)) as session:
            async with session.post("https://api.audd.io/", data=form) as resp:
                data = await resp.json(content_type=None)
        res = (data or {}).get("result")
        if res and res.get("title"):
            artist = res.get("artist", "")
            title = res.get("title", "")
            return {
                "title": title,
                "artist": artist,
                "full_title": f"{artist} - {title}" if artist else title,
                "cover": "",
                "found": True,
                "source": "audd",
            }
        logger.info("[AudD] Moslik topilmadi: %s", str(data)[:200])
    except Exception as e:
        logger.warning("[AudD] XATOLIK: %s: %s", type(e).__name__, e)
        return {"found": False, "error": f"{type(e).__name__}: {e}"}
    return {"found": False}


def _ytdlp_strategies(url: str, out_template: str, audio_quality: str = "3") -> list:
    """
    yt-dlp uchun bir necha urinish usuli (ketma-ket sinaladi):
      1) cookies.txt bilan (bo'lsa) + proxy (YTDLP_PROXY bo'lsa)
      2) cookiesiz (cookies eskirgan/yaroqsiz bo'lib qolgan holatlar uchun)
    Har biri YouTube JS challenge uchun --remote-components ejs:github ishlatadi.
    """
    base = [
        *YTDLP, "--no-progress", "-x", "--audio-format", "mp3", "--audio-quality", audio_quality,
        "--output", out_template, "--no-playlist", "--max-filesize", "15m",
        "--socket-timeout", "20", "--extractor-retries", "2",
        "--remote-components", "ejs:github",
    ]
    proxy = os.environ.get("YTDLP_PROXY", "").strip()
    proxy_args = ["--proxy", proxy] if proxy else []
    ck = _cookies_file()

    strategies = []
    if ck:
        strategies.append(base + proxy_args + ["--cookies", ck, url])
    strategies.append(base + proxy_args + [url])
    return strategies


@auto_heal
async def _download_for_recognition(url: str) -> tuple:
    async with _heavy_semaphore:        # yt-dlp (+Deno) — umumiy navbatda (xotira)
        return await _download_for_recognition_inner(url)


async def _download_for_recognition_inner(url: str) -> tuple:
    """
    Linkdan aniqlash uchun audio yuklaydi. Qaytaradi: (fayl_yoli | None, xato_matni | None).
    Har bir muvaffaqiyatsizlik logga yoziladi (avval jim yutilardi).
    """
    last_err = "noma'lum xato"
    for idx, cmd in enumerate(_ytdlp_strategies(url, "", "3"), start=1):
        tmpdir = tempfile.mkdtemp()
        cmd = [c if c != "" else os.path.join(tmpdir, "audio.%(ext)s") for c in cmd]
        try:
            rc, _, stderr = await _run_proc(cmd, 90)
        except FileNotFoundError:
            logger.error("yt-dlp topilmadi (PATH ni tekshiring)")
            return None, "yt-dlp o'rnatilmagan"
        except asyncio.TimeoutError:
            last_err = "vaqt tugadi"
            logger.warning("recognize: yt-dlp urinish %d vaqt tugadi", idx)
            continue

        files = os.listdir(tmpdir)
        if rc == 0 and files:
            return os.path.join(tmpdir, files[0]), None

        lines = stderr.decode(errors="ignore").strip().splitlines()
        last_err = lines[-1][:200] if lines else "noma'lum xato"
        logger.warning("recognize: yt-dlp urinish %d muvaffaqiyatsiz: %s", idx, last_err)
    return None, last_err


class _Breaker:
    """
    Xizmat ketma-ket xato bersa, uni vaqtincha o'chiradi (qolganlari ishlashda davom etadi).
    Cooldown'dan keyin bitta sinov: yana xato bo'lsa — darhol qayta o'chadi.
    """
    def __init__(self, name: str, threshold: int = 4, cooldown_s: int = int(os.environ.get("PROVIDER_COOLDOWN_S", "180"))):
        self.name, self.threshold, self.cooldown_s = name, threshold, cooldown_s
        self.fails, self.until = 0, 0.0

    def available(self) -> bool:
        import time
        if self.until and time.time() >= self.until:
            self.until, self.fails = 0.0, self.threshold - 1  # yarim-ochiq: bitta xato yetadi
        return not self.until

    def success(self) -> None:
        self.fails = 0

    def failure(self, err: str) -> None:
        import time
        self.fails += 1
        if self.fails >= self.threshold:
            self.until = time.time() + self.cooldown_s
            self.fails = 0
            logger.error("[%s] ketma-ket xato — %d daqiqaga o'chirildi: %s", self.name, self.cooldown_s // 60, err)

    def minutes_left(self) -> int:
        import time
        return max(0, int((self.until - time.time()) / 60) + 1) if self.until else 0


_BREAKERS = {"shazam": _Breaker("Shazam"), "acrcloud": _Breaker("ACRCloud"), "audd": _Breaker("AudD")}


async def _recognize_one(source: str) -> dict:
    """
    Musiqa aniqlash — Shazam -> ACRCloud -> AudD zanjiri.
    Natija har doim aniq sabab bilan qaytadi:
      {"found": True, ...}
      {"found": False, "reason": "no_match"}          # xizmatlar topa olmadi
      {"found": False, "reason": "download_failed"}   # linkdan audio olib bo'lmadi
      {"found": False, "reason": "no_file"}           # mahalliy fayl yo'q
    """
    is_url = source.startswith("http://") or source.startswith("https://")
    audio_path = None
    try:
        if is_url:
            audio_path, err = await _download_for_recognition(source)
            if not audio_path:
                return {"found": False, "reason": "download_failed", "error": err}
        else:
            if not os.path.exists(source):
                return {"found": False, "reason": "no_file"}
            audio_path = source

        any_answered = False
        for key, provider in (("shazam", _recognize_shazam), ("acrcloud", _recognize_acrcloud), ("audd", _recognize_audd)):
            br = _BREAKERS[key]
            if not br.available():
                continue
            result = await provider(audio_path)
            if result.get("skipped"):
                continue
            if result.get("timeout"):
                # server sekin ishlayapti — bu xizmat nosozligi emas, shuning uchun xizmatni "o'chirib" qo'ymaymiz
                logger.warning("[%s] vaqt tugadi — xizmat o'chirilmadi", br.name)
                continue
            if result.get("error"):
                br.failure(result["error"])
                continue
            br.success()
            any_answered = True
            if result.get("found"):
                return result
        # hech bir xizmat javob bera olmagan bo'lsa — bu "topilmadi" emas, xizmat nosozligi
        return {"found": False, "reason": "no_match" if any_answered else "service_down"}

    except Exception as e:
        logger.exception("recognize_music kutilmagan xato: %s", e)
        return {"found": False, "reason": "exception", "error": str(e)}
    finally:
        if is_url and audio_path:
            try:
                os.remove(audio_path)
            except Exception:
                pass


# ==================== 3 BO'LAKLI TEKSHIRUV ====================

CLIP_SECONDS = 12


async def _duration(path: str) -> float:
    try:
        _, _, err = await _run_proc(["ffmpeg", "-hide_banner", "-i", path], 30)
        m = re.search(r"Duration: (\d+):(\d+):(\d+\.?\d*)", err.decode(errors="ignore"))
        return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0.0
    except Exception as e:
        logger.warning("davomiylik aniqlanmadi: %s", e)
        return 0.0


async def _cut(path: str, start: float, out: str) -> bool:
    try:
        rc, _, _ = await _run_proc(
            ["ffmpeg", "-y", "-v", "error", "-ss", f"{start:.1f}", "-i", path, "-t", str(CLIP_SECONDS),
             "-vn", "-ac", "1", "-ar", "44100", out], 60)
        return rc == 0 and os.path.exists(out)
    except Exception as e:
        logger.warning("bo'lak kesilmadi: %s", e)
        return False


def _song_key(r: dict) -> str:
    title = re.sub(r"[(\[].*?[)\]]", "", r.get("title", ""))
    return " ".join(title.lower().split()) + "|" + r.get("artist", "").lower()[:6]


async def _recognize_parts(path: str) -> dict:
    """Boshi, o'rtasi va oxiridan bo'lak oladi. Ikkitasi bir xil chiqsa — ishonchli javob."""
    total = await _duration(path)
    room = total - CLIP_SECONDS
    # qisqa audioda bo'laklar deyarli ustma-ust tushadi — bitta urinish kifoya
    if room < CLIP_SECONDS or not shutil.which("ffmpeg"):
        return await _recognize_one(path)

    found, misses = [], []
    with tempfile.TemporaryDirectory() as tmp:
        for i, pos in enumerate((0.05, 0.5, 0.9)):
            clip = os.path.join(tmp, f"part{i}.wav")
            if not await _cut(path, room * pos, clip):
                continue
            r = await _recognize_one(clip)
            if not r.get("found"):
                misses.append(r)
                continue
            if any(_song_key(r) == _song_key(x) for x in found):
                return r
            found.append(r)

    if found:
        best = dict(found[0], uncertain=True)
        best["alternatives"] = [f"{x.get('artist', '')} — {x.get('title', '')}" for x in found[1:]]
        return best
    return misses[-1] if misses else await _recognize_one(path)


async def recognize_music(source: str) -> dict:
    if source.startswith(("http://", "https://")):
        path, err = await _download_for_recognition(source)
        if not path:
            return {"found": False, "reason": "download_failed", "error": err}
        try:
            return await _recognize_parts(path)
        finally:
            _rm_quiet(path)
    if not os.path.exists(source):
        return {"found": False, "reason": "no_file"}
    return await _recognize_parts(source)


def _rm_quiet(path: str):
    try:
        os.remove(path)
    except OSError:
        pass
