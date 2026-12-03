import aiohttp


async def get_lyrics(query: str) -> dict:
    """Qo'shiq matni olish — lyrics.ovh API"""
    try:
        async with aiohttp.ClientSession() as session:
            # Avval qidiruv
            search_url = f"https://api.lyrics.ovh/suggest/{query}"
            async with session.get(search_url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                if resp.status != 200:
                    return {"found": False}
                data = await resp.json()

            if not data.get("data"):
                return {"found": False}

            track = data["data"][0]
            artist = track.get("artist", {}).get("name", "")
            title = track.get("title", "")

            # Lyrics olish
            lyrics_url = f"https://api.lyrics.ovh/v1/{artist}/{title}"
            async with session.get(lyrics_url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                if resp.status != 200:
                    return {"found": False}
                lyrics_data = await resp.json()

            lyrics = lyrics_data.get("lyrics", "")
            if not lyrics:
                return {"found": False}

            if len(lyrics) > 3000:
                lyrics = lyrics[:3000] + "\n\n..."

            return {
                "found": True,
                "title": title,
                "artist": artist,
                "lyrics": lyrics
            }
    except Exception as e:
        return {"found": False, "error": str(e)}


async def find_song_by_lyrics(lyrics_fragment: str) -> dict:
    """
    Qo'shiq so'zlari orqali qo'shiq topish
    """
    try:
        async with aiohttp.ClientSession() as session:
            # lyrics.ovh suggest
            search_url = f"https://api.lyrics.ovh/suggest/{lyrics_fragment}"
            async with session.get(search_url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    tracks = data.get("data", [])
                    if tracks:
                        # So'zlar mos keladigan birinchi natijani topish
                        for track in tracks:
                            artist = track.get("artist", {}).get("name", "")
                            title = track.get("title", "")
                            # Lyrics ham olamiz va tekshiramiz
                            lyrics_result = await get_lyrics(f"{artist} {title}")
                            if lyrics_result.get("found"):
                                lyrics_text = lyrics_result.get("lyrics", "").lower()
                                fragment_lower = lyrics_fragment.lower()
                                # So'zlar mos kelsa
                                words = fragment_lower.split()
                                matches = sum(1 for w in words if w in lyrics_text)
                                if matches >= len(words) * 0.5:
                                    return {
                                        "found": True,
                                        "title": title,
                                        "artist": artist,
                                        "full_title": f"{artist} - {title}",
                                        "lyrics": lyrics_result.get("lyrics", "")
                                    }
                        # Mos kelmasa birinchi natijani qaytarish
                        track = tracks[0]
                        artist = track.get("artist", {}).get("name", "")
                        title = track.get("title", "")
                        lyrics_result = await get_lyrics(f"{artist} {title}")
                        return {
                            "found": True,
                            "title": title,
                            "artist": artist,
                            "full_title": f"{artist} - {title}",
                            "lyrics": lyrics_result.get("lyrics", "") if lyrics_result.get("found") else ""
                        }
    except Exception as e:
        pass

    return {"found": False}