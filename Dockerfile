FROM python:3.12-slim AS exiftool

ADD https://github.com/exiftool/exiftool/archive/3d7a0538324e9b04aa8930201b007009491321d2.tar.gz /tmp/exiftool.tar.gz
RUN echo '1c890a0324d5ad5aae6e17c1b57c620e420d2846fcfa17bbf34407a5441efbbd  /tmp/exiftool.tar.gz' | sha256sum -c - \
    && mkdir -p /opt/exiftool \
    && tar -xzf /tmp/exiftool.tar.gz --strip-components=1 -C /opt/exiftool

FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    perl ffmpeg \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir 'psycopg[binary]==3.2.13'
LABEL org.opencontainers.image.source="https://github.com/dgh1818/immich-media-tools" \
      org.opencontainers.image.description="Independent web tools for Immich live photos and reverse geocoding" \
      org.opencontainers.image.licenses="AGPL-3.0-only"

WORKDIR /app
COPY --from=exiftool /opt/exiftool /opt/exiftool
COPY app.py geocode.py immich_client.py embedded.py legacy_live_photo.py heif_xmp.config index.html i18n.js ./
ENV CID_MEDIA_ROOT=/media CID_TOOL_PORT=8765 PYTHONUNBUFFERED=1 PATH="/opt/exiftool:${PATH}"
EXPOSE 8765
CMD ["python", "app.py"]
