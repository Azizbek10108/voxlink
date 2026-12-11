"""
Bot "qora qutisi".

Muammo: hosting (Render) botni to'satdan qayta ishga tushirsa, nega ekanini bilib bo'lmaydi.
Yechim: bot har ~5 soniyada o'z holatini (xotira, qotib qolish, ishlayotgan yuklashlar) bazaga yozadi.
Qayta ishga tushganda yangi nusxa oldingi yozuvni o'qib, to'xtash sababini taxmin qiladi va adminlarga xabar beradi:
  • toza signal (SIGTERM) kelmagan + xotira limitga yaqin  -> ehtimol XOTIRA YETMADI (OOM, SIGKILL)
  • toza signal kelmagan + xotira me'yorida                -> platforma o'chirgan yoki dastur xatosi
  • toza signal bor + bot to'xtashdan oldin qotib qolgan   -> ehtimol sog'liq tekshiruvi (health check) bajarilmagan
  • toza signal bor, qotish yo'q                           -> oddiy deploy/qayta ishga tushirish — xabar berilmaydi
"""
import asyncio
import html
import logging
import os
import time
import uuid
from datetime import datetime

from sqlalchemy import update

from database import async_session, Runtime

logger = logging.getLogger(__name__)

BOOT_ID = uuid.uuid4().hex[:12]
INTERVAL = float(os.environ.get("BLACKBOX_INTERVAL", "5"))
MB = 1024 * 1024
_state = {"peak": 0, "lag_ms": 0, "lag_reset": time.monotonic(), "health": None, "last_mem": None}


def note_health() -> None:
    """/health so'rovi kelganda chaqiriladi."""
    _state["health"] = datetime.utcnow()


# ---------------- xotirani o'lchash ----------------
def _read(path: str):
    try:
        with open(path) as f:
            return f.read().strip()
    except Exception:
        return None


def _stat_value(path: str, key: str) -> int:
    txt = _read(path) or ""
    for line in txt.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0] == key and parts[1].isdigit():
            return int(parts[1])
    return 0


def tree_rss_mb():
    """Shu jarayon va uning barcha bolalari (yt-dlp, ffmpeg, deno) egallagan xotira, MB (Linux /proc). Bo'lmasa None."""
    try:
        me = os.getpid()
        parent, rss = {}, {}
        for pid in os.listdir("/proc"):
            if not pid.isdigit():
                continue
            try:
                with open(f"/proc/{pid}/stat") as f:
                    stat = f.read()
                ppid = int(stat.rsplit(") ", 1)[1].split()[1])
                with open(f"/proc/{pid}/statm") as f:
                    pages = int(f.read().split()[1])
            except Exception:
                continue
            parent[int(pid)] = ppid
            rss[int(pid)] = pages * (os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else 4096)
        total, mine = 0, {me}
        changed = True
        while changed:
            changed = False
            for pid, ppid in parent.items():
                if ppid in mine and pid not in mine:
                    mine.add(pid)
                    changed = True
        for pid in mine:
            total += rss.get(pid, 0)
        return total // MB
    except Exception:
        return None


def memory_snapshot() -> dict:
    """{'used_mb', 'limit_mb', 'source'} — konteyner (cgroup) darajasida: aynan hosting shuni o'lchab, limitdan oshsa o'ldiradi."""
    env_limit = os.environ.get("MEMORY_LIMIT_MB", "").strip()
    env_limit = int(env_limit) if env_limit.isdigit() else None
    cur = _read("/sys/fs/cgroup/memory.current")                       # cgroup v2
    if cur and cur.isdigit():
        used = int(cur) - _stat_value("/sys/fs/cgroup/memory.stat", "inactive_file")   # kesh (qayta ishlatiladigan) hisobga olinmaydi
        lim = _read("/sys/fs/cgroup/memory.max")
        limit_mb = int(lim) // MB if lim and lim.isdigit() else env_limit
        return {"used_mb": max(0, used) // MB, "limit_mb": limit_mb, "source": "cgroup2"}
    cur = _read("/sys/fs/cgroup/memory/memory.usage_in_bytes")        # cgroup v1
    if cur and cur.isdigit():
        used = int(cur) - _stat_value("/sys/fs/cgroup/memory/memory.stat", "total_inactive_file")
        lim = _read("/sys/fs/cgroup/memory/memory.limit_in_bytes")
        limit_mb = int(lim) // MB if lim and lim.isdigit() and int(lim) < 2 ** 60 else env_limit
        return {"used_mb": max(0, used) // MB, "limit_mb": limit_mb, "source": "cgroup1"}
    return {"used_mb": tree_rss_mb(), "limit_mb": env_limit, "source": "proc"}


# ---------------- yozuv va tahlil ----------------
_PREV_FIELDS = ("boot_id", "started_at", "last_seen", "mem_mb", "mem_peak_mb", "mem_limit_mb", "lag_ms",
                "health_last", "jobs_active", "graceful", "note")


async def _upsert_boot():
    """Yangi ishga tushishni yozadi va OLDINGI yozuvni (dict) qaytaradi (yo'q bo'lsa None)."""
    now = datetime.utcnow()
    async with async_session() as s:
        row = await s.get(Runtime, 1)
        prev = None
        if row:
            prev = {f: getattr(row, f) for f in _PREV_FIELDS}
            row.boot_id, row.started_at, row.last_seen = BOOT_ID, now, now
            row.mem_mb = row.mem_limit_mb = row.health_last = None
            row.mem_peak_mb, row.lag_ms, row.jobs_active, row.graceful, row.note = 0, 0, "", False, ""
        else:
            s.add(Runtime(id=1, boot_id=BOOT_ID, started_at=now, last_seen=now, mem_peak_mb=0, lag_ms=0,
                          jobs_active="", graceful=False, note=""))
        await s.commit()
    return prev


def analyze(prev: dict, now: datetime):
    """Oldingi nusxa to'xtash sababini taxmin qiladi. Qaytaradi: (xabar berish kerakmi, HTML matn)."""
    if not prev or prev.get("boot_id") == BOOT_ID:
        return False, ""
    gap = int((now - prev["last_seen"]).total_seconds())
    if gap > 6 * 3600:
        return False, ""                                    # juda eski yozuv — dolzarb emas
    uptime = max(0, int((prev["last_seen"] - prev["started_at"]).total_seconds()))
    mem, peak, lim = prev.get("mem_mb"), prev.get("mem_peak_mb"), prev.get("mem_limit_mb")
    lag = (prev.get("lag_ms") or 0) / 1000
    high = bool(lim) and max(mem or 0, peak or 0) >= 0.85 * lim

    if not prev.get("graceful"):
        if high:
            verdict = "🔴 <b>Ehtimol XOTIRA YETMADI (OOM)</b> — hosting jarayonni majburan o'ldirgan."
            advice = ("Yechim: bir vaqtda kamroq ish (MAX_CONCURRENT_JOBS=1), AUDIO_FORMAT=m4a, "
                      "yoki ko'proq xotirali tarif.")
        else:
            verdict = ("🟠 <b>To'satdan to'xtagan</b> (toza to'xtatish signali kelmagan), xotira esa me'yorda edi — "
                       "platforma o'chirgan yoki dasturda jiddiy xato bo'lgan.")
            advice = "Aniq sabab: Render → Events bo'limida yozilgan bo'ladi."
    elif lag >= 5:
        verdict = (f"🟡 Platforma botni signal bilan to'xtatgan, bot esa to'xtashdan oldin ~{lag:.0f} soniya qotib qolgan edi — "
                   "ehtimol <b>sog'liq tekshiruvi (health check)</b> bajarilmagan.")
        advice = "Yechim: Render → Settings → Health Check Path ni bo'sh qoldiring (UptimeRobot baribir kuzatadi)."
    else:
        return False, ""                                    # oddiy deploy / qayta ishga tushirish

    lines = [
        "♻️ <b>Bot qayta ishga tushdi</b>", "",
        verdict, "",
        f"⏱ Oldingi nusxa ishladi: <b>{uptime // 60} daq {uptime % 60} s</b>",
        f"🕐 To'xtash va yangi ishga tushish orasida: {gap} s",
    ]
    if mem is not None:
        pct = f" ({mem * 100 // lim}%)" if lim else ""
        lines.append(f"🧠 Oxirgi xotira: <b>{mem} MB</b>" + (f" / {lim} MB{pct}" if lim else "")
                     + (f", eng yuqorisi {peak} MB" if peak else ""))
    if lag:
        lines.append(f"🐢 Event loop eng katta kechikishi: {lag:.1f} s")
    if prev.get("jobs_active"):
        lines.append(f"📥 To'xtash paytida ishlayotgan: <code>{html.escape(prev['jobs_active'][:200])}</code>")
    lines += ["", advice]
    return True, "\n".join(lines)


async def boot(bot, admin_ids: list) -> None:
    """Ishga tushganda chaqiriladi: oldingi nusxa sababini tahlil qiladi, kerak bo'lsa adminlarga xabar beradi."""
    try:
        prev = await _upsert_boot()
        notify, text = analyze(prev, datetime.utcnow())
        if notify:
            logger.warning("Oldingi nusxa g'ayritabiiy to'xtagan: %s", text.replace("\n", " | ")[:300])
            for admin_id in admin_ids:
                try:
                    await bot.send_message(admin_id, text, parse_mode="HTML")
                except Exception as e:  # noqa: BLE001
                    logger.warning("adminga qora quti xabari yuborilmadi (%s): %s", admin_id, e)
    except Exception as e:  # noqa: BLE001
        logger.warning("blackbox.boot xatosi: %s", e)


async def _write(snap: dict, jobs: list) -> None:
    async with async_session() as s:
        await s.execute(
            update(Runtime).where(Runtime.id == 1, Runtime.boot_id == BOOT_ID).values(
                last_seen=datetime.utcnow(), mem_mb=snap.get("used_mb"), mem_peak_mb=_state["peak"],
                mem_limit_mb=snap.get("limit_mb"), lag_ms=_state["lag_ms"], health_last=_state["health"],
                jobs_active=", ".join(jobs)[:300],
            )
        )
        await s.commit()


async def monitor_loop(get_jobs=lambda: []) -> None:
    """Har INTERVAL soniyada holatni bazaga yozadi va event loop kechikishini o'lchaydi (qotib qolish belgisi)."""
    loop = asyncio.get_running_loop()
    last = time.monotonic()
    while True:
        await asyncio.sleep(INTERVAL)
        now_m = time.monotonic()
        lag = max(0.0, now_m - last - INTERVAL)             # uxlash kutilganidan qancha ko'p cho'zildi
        last = now_m
        if now_m - _state["lag_reset"] > 60:
            _state["lag_ms"], _state["lag_reset"] = 0, now_m
        _state["lag_ms"] = max(_state["lag_ms"], int(lag * 1000))
        try:
            snap = await loop.run_in_executor(None, memory_snapshot)   # /proc ni o'qish event loopni bloklamasin
            used = snap.get("used_mb")
            if used is not None:
                _state["peak"] = max(_state["peak"], used)
                _state["last_mem"] = snap
            await _write(snap, list(get_jobs()))
        except Exception as e:  # noqa: BLE001
            logger.warning("blackbox yozuv xatosi: %s", e)


async def mark_graceful() -> None:
    """Toza to'xtatishda (SIGTERM) chaqiriladi."""
    try:
        async with async_session() as s:
            await s.execute(update(Runtime).where(Runtime.id == 1, Runtime.boot_id == BOOT_ID)
                            .values(graceful=True, last_seen=datetime.utcnow()))
            await s.commit()
    except Exception as e:  # noqa: BLE001
        logger.warning("mark_graceful xatosi: %s", e)


async def mark_crash(err: BaseException) -> None:
    try:
        async with async_session() as s:
            await s.execute(update(Runtime).where(Runtime.id == 1, Runtime.boot_id == BOOT_ID)
                            .values(note=f"crash: {type(err).__name__}: {str(err)[:200]}", last_seen=datetime.utcnow()))
            await s.commit()
    except Exception:  # noqa: BLE001
        pass


def memory_ratio():
    """Oxirgi o'lchangan xotira ulushi (0..1) yoki None. monitor_loop har INTERVAL soniyada yangilaydi — o'qish bepul."""
    try:
        snap = _state.get("last_mem") or {}
        used, lim = snap.get("used_mb"), snap.get("limit_mb")
        if used is not None and lim and int(lim) > 0:
            return used / int(lim)
    except Exception:  # noqa: BLE001
        pass
    return None
