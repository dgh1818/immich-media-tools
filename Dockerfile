FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    libimage-exiftool-perl ffmpeg \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir 'psycopg[binary]==3.2.13'
LABEL org.opencontainers.image.source="https://github.com/dgh1818/immich-media-tools" \
      org.opencontainers.image.description="Independent web tools for Immich live photos and reverse geocoding" \
      org.opencontainers.image.licenses="AGPL-3.0-only"

WORKDIR /app
COPY app.py geocode.py immich_client.py embedded.py index.html ./
ENV CID_MEDIA_ROOT=/media CID_TOOL_PORT=8765 PYTHONUNBUFFERED=1
EXPOSE 8765
CMD ["python", "app.py"]
