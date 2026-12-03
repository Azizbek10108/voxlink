"""
Shazam aniqlash ishchisi — ALOHIDA jarayonda ishlaydi.

Nega alohida? Bot ishlab turganda `pip install -U shazamio` qilinsa, yangi versiya
KEYINGI chaqiruvdayoq ishlatiladi (botni qayta ishga tushirish shart emas). Kutubxona
buzilsa ham bot jarayoni qulamaydi — faqat shu ishchi xato beradi.

Ishlatilishi: python shazam_worker.py <audio_fayl>   ->   oxirgi qatorda JSON chiqaradi.
"""
import asyncio
import json
import sys


async def _main(path: str) -> dict:
    from shazamio import Shazam
    shazam = Shazam()
    result = await shazam.recognize(path)
    if not result or "track" not in result:
        result = await shazam.recognize(path)  # ikkinchi urinish
    if result and "track" in result:
        t = result["track"]
        return {
            "found": True,
            "title": t.get("title", ""),
            "artist": t.get("subtitle", ""),
            "cover": (t.get("images") or {}).get("coverart", ""),
        }
    return {"found": False}


if __name__ == "__main__":
    try:
        out = asyncio.run(_main(sys.argv[1]))
    except Exception as e:  # noqa: BLE001
        out = {"found": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}
    print(json.dumps(out, ensure_ascii=False))
