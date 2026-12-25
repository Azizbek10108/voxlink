# VoxLink Lite — kichik serverlar uchun yengil imidj (Render / Back4app / Railway / VPS).
# Ichida: Python, ffmpeg (audio uchun), Deno (YouTube uchun yt-dlp talab qiladi).
FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DENO_INSTALL=/usr/local \
    MAX_CONCURRENT_JOBS=1 \
    MALLOC_ARENA_MAX=2 \
    SHAZAM_WORKERS=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg curl unzip ca-certificates \
    && curl -fsSL https://deno.land/install.sh | sh \
    && apt-get purge -y --auto-remove unzip \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt && pip install -U --pre "yt-dlp[default]"

COPY . .

# Yangilash admin paneldagi "🔄 Kutubxonalarni yangilash" tugmasi orqali qilinadi.
# (Ixtiyoriy: UPDATE_ON_START=1 qo'ysangiz, har ishga tushganda ham yangilaydi.)
CMD ["python", "main.py"]
