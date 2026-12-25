import asyncio
import os
import tempfile
import base64
import hashlib
import hmac
import time
import aiohttp
import logging

logger = logging.getLogger(__name__)


async def recognize_video(file_path: str) -> dict:
    """Video/audio fayldan film/serial/musiqa aniqlash"""
    try:
        from config import ACRCLOUD_KEY, ACRCLOUD_SECRET, ACRCLOUD_HOST
    except ImportError:
        return {"found": False, "error": "ACRCloud sozlanmagan"}

    try:
        tmpdir = tempfile.mkdtemp()
        audio_path = os.path.join(tmpdir, "sample.mp3")

        cmd = [
            "ffmpeg", "-i", file_path,
            "-t", "30",
            "-ar", "8000",
            "-ac", "1",
            "-f", "mp3",
            "-y", audio_path
        ]
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        _, ff_err = await asyncio.wait_for(proc.communicate(), timeout=30)

        if proc.returncode != 0 or not os.path.exists(audio_path):
            logger.error("ffmpeg xatosi (code=%s): %s", proc.returncode,
                         ff_err.decode(errors="ignore")[-200:])
            return {"found": False, "reason": "ffmpeg_failed", "error": "Audio ajratib bo'lmadi"}

        result = await _identify(audio_path, ACRCLOUD_KEY, ACRCLOUD_SECRET, ACRCLOUD_HOST)

        try:
            os.remove(audio_path)
        except:
            pass

        return result

    except FileNotFoundError:
        logger.error("ffmpeg o'rnatilmagan — ACRCloud namunasi tayyorlanmadi")
        return {"found": False, "reason": "ffmpeg_missing", "error": "ffmpeg yo'q"}
    except Exception as e:
        logger.exception("recognize_video xatosi")
        return {"found": False, "error": str(e)}


async def _identify(audio_path: str, key: str, secret: str, host: str) -> dict:
    try:
        with open(audio_path, "rb") as f:
            audio_data = f.read()

        timestamp = str(int(time.time()))
        string_to_sign = f"POST\n/v1/identify\n{key}\naudio\n1\n{timestamp}"
        signature = base64.b64encode(
            hmac.new(secret.encode(), string_to_sign.encode(), hashlib.sha1).digest()
        ).decode()

        data = aiohttp.FormData()
        data.add_field("access_key", key)
        data.add_field("sample_bytes", str(len(audio_data)))
        data.add_field("timestamp", timestamp)
        data.add_field("signature", signature)
        data.add_field("data_type", "audio")
        data.add_field("signature_version", "1")
        data.add_field("sample", audio_data, filename="sample.mp3", content_type="audio/mp3")

        url = f"https://{host}/v1/identify"

        async with aiohttp.ClientSession() as session:
            async with session.post(url, data=data, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                text = await resp.text()
                try:
                    import json
                    result = json.loads(text)
                except:
                    result = {"status": {"code": -1, "msg": text}}

        if result.get("status", {}).get("code") == 0:
            metadata = result.get("metadata", {})

            music = metadata.get("music", [])
            if music:
                track = music[0]
                return {
                    "found": True,
                    "type": "music",
                    "title": track.get("title", ""),
                    "artist": track.get("artists", [{}])[0].get("name", ""),
                }

            videos = metadata.get("videos", [])
            if videos:
                video = videos[0]
                return {
                    "found": True,
                    "type": "video",
                    "title": video.get("title", ""),
                }

            # status.code == 0 lekin na music, na video topilmagan — bu haqiqiy
            # "bazada bunday audio yo'q" holati (masalan sun'iy tezlashtirilgan/
            # reverb qo'shilgan remiks, yoki "edit" videoning maxsus miksi).
            return {"found": False, "reason": "no_match"}

        # status.code != 0 — bu ENDI "bazada yo'q" degani emas, balki ACRCloud
        # tomonidan qaytarilgan XATOLIK (masalan API so'rov limiti tugagan,
        # kalit/hisob muammosi, yoki tarmoq xatosi). Bularni alohida ajratamiz —
        # aks holda bot buni foydalanuvchiga "topilmadi" deb noto'g'ri ko'rsatib,
        # haqiqiy sababni (masalan limit tugaganini) yashirib qo'yadi.
        err_code = result.get("status", {}).get("code")
        err_msg = result.get("status", {}).get("msg", "noma'lum xato")
        logger.error("[ACR] XATOLIK (code=%s): %s", err_code, err_msg)
        return {"found": False, "reason": "api_error", "error": f"ACRCloud xatosi ({err_code}): {err_msg}"}

    except Exception as e:
        return {"found": False, "reason": "exception", "error": str(e)}


