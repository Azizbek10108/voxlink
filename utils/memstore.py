"""
Xotirani nazorat qilish:

1) TTLStore — oddiy dict kabi ishlaydi, lekin yozilgan yozuvlar `ttl` soniyadan keyin va umumiy soni `max_items`
   dan oshganda (eng eskilari) AVTOMATIK o'chiriladi. Avval url_storage / search_storage hech qachon tozalanmasdi:
   har bir foydalanuvchi bilan lug'at o'sib borar edi (xotira "oqishi").
2) memory_cleanup_loop — har 10 daqiqada hamma saqlagichlarni, spam-himoya lug'atlarini va vaqtinchalik
   fayllar papkasini (tmp_voxlink) tozalaydi.
"""
import asyncio
import logging
import os
import shutil
import tempfile
import time

logger = logging.getLogger(__name__)


class TTLStore(dict):
    def __init__(self, ttl: int, max_items: int = 20000):
        super().__init__()
        self.ttl, self.max_items = ttl, max_items
        self._ts = {}

    def __setitem__(self, key, value):
        super().__setitem__(key, value)
        self._ts[key] = time.time()

    def __delitem__(self, key):
        super().__delitem__(key)
        self._ts.pop(key, None)

    def pop(self, key, *default):
        self._ts.pop(key, None)
        return super().pop(key, *default)

    def setdefault(self, key, default=None):
        if key not in self:
            self[key] = default
        return super().get(key)

    def update(self, *args, **kwargs):
        for k, v in dict(*args, **kwargs).items():
            self[k] = v

    def clear(self):
        super().clear()
        self._ts.clear()

    def prune(self) -> int:
        """Muddati o'tgan va ortiqcha (eng eski) yozuvlarni o'chiradi. Qaytaradi: o'chirilganlar soni."""
        now, removed = time.time(), 0
        for k, t in list(self._ts.items()):
            if now - t > self.ttl:
                dict.pop(self, k, None)
                self._ts.pop(k, None)
                removed += 1
        extra = len(self) - self.max_items
        if extra > 0:
            for k in sorted(self._ts, key=self._ts.get)[:extra]:
                dict.pop(self, k, None)
                self._ts.pop(k, None)
                removed += 1
        return removed


def tmp_dir_setup(path: str = "tmp_voxlink") -> str:
    """Hamma vaqtinchalik fayllar (mkdtemp) alohida papkaga tushadi — shunda uni xavfsiz tozalay olamiz."""
    full = os.path.abspath(path)
    os.makedirs(full, exist_ok=True)
    # Oldingi nusxa (OOM bilan o'lgan bo'lsa) yarim yuklangan fayllarni qoldirgan bo'lishi mumkin — ishga tushganda hammasini tozalaymiz
    for name in os.listdir(full):
        p = os.path.join(full, name)
        try:
            shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)
        except Exception:
            pass
    tempfile.tempdir = full
    return full


def tmp_dir_cleanup(path: str, max_age_s: int = 30 * 60) -> int:
    """Papkadagi `max_age_s` dan eski fayl/papkalarni o'chiradi (xatolik bilan to'xtab qolgan yuklashlar qoldig'i)."""
    removed, now = 0, time.time()
    try:
        for name in os.listdir(path):
            p = os.path.join(path, name)
            try:
                if now - os.path.getmtime(p) > max_age_s:
                    shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)
                    removed += 1
            except Exception:
                pass
    except FileNotFoundError:
        pass
    return removed


async def memory_cleanup_loop(stores: list, tmp_path: str = None, interval_s: int = 600):
    """Har `interval_s` soniyada: saqlagichlar, throttling lug'atlari va tmp papkani tozalaydi."""
    while True:
        await asyncio.sleep(interval_s)
        try:
            removed = sum(s.prune() for s in stores)
            try:
                from middlewares.throttling import prune_throttling
                removed += prune_throttling()
            except Exception:
                pass
            files = tmp_dir_cleanup(tmp_path) if tmp_path else 0
            if removed or files:
                logger.info("Xotira tozalandi: %d yozuv, %d vaqtinchalik fayl/papka. Saqlagichlar: %s",
                            removed, files, [len(s) for s in stores])
        except Exception:
            logger.exception("memory_cleanup_loop xatosi")
