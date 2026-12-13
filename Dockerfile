FROM python:3.11-slim-bookworm

ARG INSTALL_AZURE_TTS=false

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    SEED_DATA_DIR=/app/Data \
    DATA_DIR=/data \
    AUDIO_DIR=/audio

WORKDIR /app

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        ca-certificates \
        ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-tts.txt ./
RUN pip install --upgrade pip && \
    pip install -r requirements.txt && \
    if [ "$INSTALL_AZURE_TTS" = "true" ]; then pip install -r requirements-tts.txt; fi

COPY config.py main.py tts.py chatGPT.py voice_data.py cog.py ./
COPY Data/ ./Data/

RUN mkdir -p /data /audio

VOLUME ["/data", "/audio"]

HEALTHCHECK --interval=60s --timeout=10s --start-period=15s --retries=3 \
    CMD ["python", "main.py", "--check-config"]

CMD ["python", "main.py"]
