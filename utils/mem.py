"""Xotira o'lchovi (qo'riqchi va navbat uchun)."""
import os


MB = 1024 * 1024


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


def _classify(argv: list, pid: int, me: int) -> str:
    if pid == me:
        return "bot"
    exe = os.path.basename(argv[0]) if argv and argv[0] else ""
    if exe == "deno":
        return "deno"
    if exe == "ffmpeg":
        return "ffmpeg"
    if any("shazam_worker" in a for a in argv):
        return "shazam"
    if exe.startswith("python") and any("yt_dlp" in a or "yt-dlp" in a for a in argv):
        return "ytdlp"
    return "boshqa"


def tree_breakdown() -> dict:
    """Bot va uning bolalari xotirasi (MB) turlar bo'yicha: {'bot':..,'ytdlp':..,'deno':..,'ffmpeg':..,'shazam':..,'boshqa':..}."""
    out = {}
    try:
        me = os.getpid()
        page = os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else 4096
        parent, rss, argvs = {}, {}, {}
        for pid in os.listdir("/proc"):
            if not pid.isdigit():
                continue
            try:
                with open(f"/proc/{pid}/stat") as f:
                    stat = f.read()
                parent[int(pid)] = int(stat.rsplit(") ", 1)[1].split()[1])
                with open(f"/proc/{pid}/statm") as f:
                    rss[int(pid)] = int(f.read().split()[1]) * page
                with open(f"/proc/{pid}/cmdline", "rb") as f:
                    argvs[int(pid)] = f.read().decode(errors="ignore").split("\0")
            except Exception:
                continue
        mine, changed = {me}, True
        while changed:
            changed = False
            for pid, ppid in parent.items():
                if ppid in mine and pid not in mine:
                    mine.add(pid)
                    changed = True
        for pid in mine:
            cls = _classify(argvs.get(pid, []), pid, me)
            out[cls] = out.get(cls, 0) + rss.get(pid, 0) // MB
    except Exception:  # noqa: BLE001
        pass
    return out


def memory_unreclaimable_mb():
    """Konteynerning QAYTA TIKLANMAYDIGAN xotirasi (anon + shmem/tmpfs + yadro), MB. Kesh (fayl) KIRMAYDI —
    hosting aynan shu tugaganda jarayonni o'ldiradi. Aniqlab bo'lmasa None."""
    try:
        if _read("/sys/fs/cgroup/memory.current") is not None:                 # cgroup v2
            st = "/sys/fs/cgroup/memory.stat"
            kern = _stat_value(st, "kernel") or (_stat_value(st, "slab_unreclaimable") + _stat_value(st, "kernel_stack")
                                                   + _stat_value(st, "pagetables"))
            return (_stat_value(st, "anon") + _stat_value(st, "shmem") + kern) // MB
        if _read("/sys/fs/cgroup/memory/memory.usage_in_bytes") is not None:    # cgroup v1
            st = "/sys/fs/cgroup/memory/memory.stat"
            return (_stat_value(st, "total_rss") + _stat_value(st, "total_shmem")) // MB
    except Exception:  # noqa: BLE001
        pass
    return None


def _dir_mb(path) -> int:
    total = 0
    try:
        for root, _dirs, files in os.walk(path):
            for fn in files:
                try:
                    total += os.path.getsize(os.path.join(root, fn))
                except OSError:
                    pass
    except Exception:  # noqa: BLE001
        pass
    return total // MB


def memory_detail() -> str:
    """Qisqa matn: kim qancha xotira egallayapti (qora quti hisobotiga va qo'riqchi logiga yoziladi)."""
    import tempfile
    bd = tree_breakdown()
    parts = [f"{k} {bd[k]}" for k in ("bot", "ytdlp", "deno", "ffmpeg", "shazam", "boshqa") if bd.get(k)]
    try:
        st = "/sys/fs/cgroup/memory.stat"
        if _read("/sys/fs/cgroup/memory.current") is not None:
            parts.append(f"cg: anon {_stat_value(st, 'anon') // MB} fayl-kesh {_stat_value(st, 'file') // MB} "
                         f"tmpfs {_stat_value(st, 'shmem') // MB}")
    except Exception:  # noqa: BLE001
        pass
    if tempfile.tempdir:
        parts.append(f"tmp-papka {_dir_mb(tempfile.tempdir)} MB")
    return " | ".join(parts)[:290]


def memory_ratio():
    """Hozirgi xotira ulushi (0..1) yoki None. Kichik fayllarni o'qish — arzon, shuning uchun jonli o'lchaymiz."""
    try:
        snap = memory_snapshot()
        used, lim = snap.get("used_mb"), snap.get("limit_mb")
        if used is not None and lim and int(lim) > 0:
            return used / int(lim)
    except Exception:  # noqa: BLE001
        pass
    return None
