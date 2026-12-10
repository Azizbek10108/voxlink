"""
Server diagnostikasi — admin paneldagi "🩺 Diagnostika" tugmasi uchun.
Har bir qadam alohida vaqt cheklovi bilan ishlaydi va xato bersa ham qolganlariga xalaqit bermaydi.
Natijada MAXFIY ma'lumot (token, parol, baza manzili, cookies qiymatlari) chiqmaydi.
"""
import asyncio
import html
import math
import os
import shutil
import struct
import tempfile
import time
import wave

from sqlalchemy import text

_TEST_YT_URL = "https://www.youtube.com/watch?v=jNQXAC9IVRw"   # 19 soniyalik eng qisqa mashhur video


def _cpu_bench() -> float:
    t0 = time.perf_counter()
    sum(i * i for i in range(1_500_000))
    return time.perf_counter() - t0


def _proc_counts() -> dict:
    """Hozir ishlayotgan yt-dlp / ffmpeg / deno jarayonlari soni (Linux). Hech kim yuklamayotganda 0 bo'lishi kerak."""
    counts = {"yt-dlp": 0, "ffmpeg": 0, "deno": 0}
    try:
        for pid in os.listdir("/proc"):
            if not pid.isdigit():
                continue
            try:
                argv = open(f"/proc/{pid}/cmdline", "rb").read().decode(errors="ignore").split("\0")
                state = open(f"/proc/{pid}/stat").read().split(") ")[-1].split()[0]
            except Exception:
                continue
            if state == "Z" or not argv or not argv[0]:
                continue
            exe = os.path.basename(argv[0])
            if exe == "ffmpeg":
                counts["ffmpeg"] += 1
            elif exe == "deno":
                counts["deno"] += 1
            elif exe.startswith("python") and any("yt_dlp" in a for a in argv):
                counts["yt-dlp"] += 1
    except Exception:
        pass
    return counts


def _rss_mb() -> str:
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS"):
                    return f"{int(line.split()[1]) / 1024:.0f} MB"
    except Exception:
        pass
    return "?"


def _make_tone(path: str, seconds: int = 8) -> None:
    rate = 22050
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / rate))) for i in range(rate * seconds)))


def _line(ok: bool, label: str, secs: float = None, note: str = "") -> str:
    t = f" — <b>{secs:.1f} s</b>" if secs is not None else ""
    n = f"  <i>{html.escape(note[:110])}</i>" if note else ""
    return f"{'✅' if ok else '❌'} {label}{t}{n}"


async def run_diagnostics() -> str:
    from database import async_session
    from utils import downloader as d
    from utils import lyrics as lyr

    out = ["🩺 <b>Server diagnostikasi</b>", ""]
    loop = asyncio.get_running_loop()

    # 1) Protsessor tezligi
    cpu = await loop.run_in_executor(None, _cpu_bench)
    verdict = "tez" if cpu < 0.4 else ("o'rtacha" if cpu < 0.8 else "SEKIN (CPU cheklangan, masalan Render Free ≈0.1 CPU)")
    out.append(f"{'✅' if cpu < 0.8 else '⚠️'} Protsessor testi: <b>{cpu:.2f} s</b> — {verdict}")
    out.append("   <i>(oddiy kompyuterda taxminan 0.08–0.3 s bo'ladi; 0.8 s dan ko'p bo'lsa — server sekin)</i>")
    from utils import blackbox
    snap = blackbox.memory_snapshot()
    if snap.get("used_mb") is not None:
        lim = snap.get("limit_mb")
        pct = f" ({snap['used_mb'] * 100 // lim}%)" if lim else ""
        warn = "⚠️" if lim and snap["used_mb"] >= 0.8 * lim else "✅"
        out.append(f"{warn} Konteyner xotirasi: <b>{snap['used_mb']} MB</b>" + (f" / {lim} MB{pct}" if lim else "")
                   + f"  <i>(eng yuqorisi: {blackbox._state['peak']} MB)</i>")
    out.append(f"🐢 Event loop kechikishi (so'nggi daqiqada eng katta): <b>{blackbox._state['lag_ms']} ms</b>"
               + ("  ⚠️ <i>bot qotib qolgan</i>" if blackbox._state["lag_ms"] >= 3000 else ""))
    out.append(f"🧠 Bot jarayoni: {_rss_mb()}")
    pc = _proc_counts()
    busy = sum(pc.values())
    out.append(f"{'✅' if busy == 0 else '⚠️'} Fon jarayonlari: yt-dlp {pc['yt-dlp']}, ffmpeg {pc['ffmpeg']}, deno {pc['deno']}"
               + ("" if busy == 0 else "  <i>(hech kim yuklamayotgan bo'lsa va bu 0 dan katta bo'lsa — jarayonlar qolib ketgan, qayta ishga tushiring)</i>"))
    out.append("")

    # 2) Dasturlar
    v = d.get_versions()
    out.append(f"{'✅' if shutil.which('ffmpeg') else '❌'} ffmpeg   {'✅' if shutil.which('ffprobe') else '❌'} ffprobe   "
               f"{'✅' if shutil.which('deno') else '⚠️'} deno   {'🍪' if d.has_cookies() else '—'} cookies")
    out.append(f"📦 yt-dlp <code>{v.get('yt-dlp') or '—'}</code> • shazamio <code>{v.get('shazamio') or '—'}</code>")
    out.append("")

    # 3) Baza
    try:
        t0 = time.monotonic()
        async with async_session() as s:
            for _ in range(3):
                await s.execute(text("SELECT 1"))
        out.append(_line(True, "Baza (3 ta so'rov)", time.monotonic() - t0, "Neon uxlab qolgan bo'lsa birinchisi sekin"))
    except Exception as e:  # noqa: BLE001
        out.append(_line(False, "Baza", None, f"{type(e).__name__}"))

    # 4) YouTube ma'lumoti (bloklanganmi?)
    t0 = time.monotonic()
    try:
        info = await asyncio.wait_for(d.get_video_info(_TEST_YT_URL), timeout=150)
        if info.get("title") and not info.get("error"):
            out.append(_line(True, "YouTube havola ma'lumoti", time.monotonic() - t0, info["title"]))
        else:
            err = str(info.get("error", "noma'lum"))
            blocked = "not a bot" in err or "Sign in" in err
            out.append(_line(False, "YouTube havola ma'lumoti" + (" (BLOKLANGAN)" if blocked else ""), time.monotonic() - t0, err.replace("ERROR: ", "")))
    except asyncio.TimeoutError:
        out.append(_line(False, "YouTube havola ma'lumoti", 150, "150 s da javob bermadi"))
    except Exception as e:  # noqa: BLE001
        out.append(_line(False, "YouTube havola ma'lumoti", time.monotonic() - t0, type(e).__name__))

    # 5) YouTube qidiruvi
    t0 = time.monotonic()
    try:
        res = await asyncio.wait_for(d.search_media("shape of you", limit=1), timeout=120)
        out.append(_line(bool(res), "YouTube qidiruvi", time.monotonic() - t0, f"{len(res or [])} ta natija"))
    except asyncio.TimeoutError:
        out.append(_line(False, "YouTube qidiruvi", 120, "120 s da javob bermadi"))
    except Exception as e:  # noqa: BLE001
        out.append(_line(False, "YouTube qidiruvi", time.monotonic() - t0, type(e).__name__))
    out.append("")

    # 6) Matn xizmatlari
    try:
        for name, ok, secs, note in await lyr.check_providers():
            out.append(_line(ok, f"Matn: {name}", secs, note))
    except Exception as e:  # noqa: BLE001
        out.append(_line(False, "Matn xizmatlari", None, type(e).__name__))

    # 7) Shazam (sintetik ovoz — "mos topilmadi" NORMAL natija, muhimi javob bergani va vaqti)
    tmp = tempfile.mkdtemp()
    try:
        wav = os.path.join(tmp, "tone.wav")
        _make_tone(wav)
        t0 = time.monotonic()
        r = await asyncio.wait_for(d._recognize_shazam(wav), timeout=d.SHAZAM_TIMEOUT + 15)
        dt = time.monotonic() - t0
        if r.get("timeout"):
            out.append(_line(False, "Shazam", dt, f"{d.SHAZAM_TIMEOUT} s da javob bermadi — server sekin"))
        elif r.get("error"):
            out.append(_line(False, "Shazam", dt, str(r["error"])))
        elif r.get("skipped"):
            out.append(_line(False, "Shazam", dt, "yangilanish ketmoqda, keyinroq urinib ko'ring"))
        else:
            out.append(_line(True, "Shazam javob berdi", dt, "(sintetik ovoz, mos topilmasligi normal)"))
    except asyncio.TimeoutError:
        out.append(_line(False, "Shazam", d.SHAZAM_TIMEOUT + 15, "javob bermadi"))
    except Exception as e:  # noqa: BLE001
        out.append(_line(False, "Shazam", None, type(e).__name__))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    prov = " • ".join(f"{'🟢' if not mins else '🔴'} {name}" + (f" ({mins} daq.)" if mins else "") for name, mins in d.provider_status())
    out.append(f"🎵 Aniqlash xizmatlari holati: {prov}")
    out.append("")
    out.append("<i>Bu natijani menga yuborsangiz, sekinlik sababini aniq ayta olaman.</i>")
    return "\n".join(out)
