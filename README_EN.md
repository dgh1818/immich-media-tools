# Immich Media Tools

[中文](README.md) | English

An independent Docker web app for HUAWEI moving photos and Petal Maps reverse geocoding. It works with the official Immich server and does not require a custom server. Set an access password when opening the app for the first time; use the language button to switch between English and Chinese.

Published images: `ghcr.io/dgh1818/immich-media-tools:latest` and `docker.io/dgh18/immich-media-tools:latest`, for `linux/amd64` and `linux/arm64`. A version tag such as `0.2.0` can be used instead of `latest`. The release workflow tests the project and publishes both images; Docker Hub publishing requires the repository secrets `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN`.

## Moving photos

Choose a mounted media folder, scan for matching photo and video names in the same folder or across folders, and preview the pairs before selecting them. Each pair gets the same UUID as `ContentIdentifier`:

- **Write to media files:** embeds the identifier in JPEG, HEIC or HEIF photos and MP4 videos while preserving modification times. Photos are rewritten using a temporary copy; supported MP4 files receive a small metadata append without video transcoding. JPEGs with existing XMP or MPF, videos with existing XMP, multiple hard links and unsupported layouts are skipped. HEIC/HEIF support requires ExifTool 13.49 or newer; the release image includes a compatible version.
- **Create XMP sidecars:** leaves the media files unchanged and creates an XMP sidecar for each file. Keep the sidecars with the media when moving or backing up files.

The legacy-photo tool also pairs moving photos from HarmonyOS 4.2 and earlier. It previews and extracts the photo and video into `Immich-Moving-Photos/<filename>/` beside the original and embeds the same identifier in both. The original remains untouched; an existing output folder is never overwritten. Supported names follow `IMG_YYYYMMDD_HHMMSS[_N].jpg`, optionally with a `_LIVE` suffix. Existing JPEG XMP/MPF and unsupported MP4 layouts are skipped. Include the output folder in your external library and scan it in Immich to import the new files; extraction does not delete or replace the original.

After connecting to Immich, selected pairs can also be linked directly without triggering a full-library metadata job. Direct linking changes the Immich database; it does not immediately update stored metadata. When files are reimported, the official server can read supported embedded identifiers or sidecars. Full official-server reimport of HEIC/HEIF embedded identifiers has not yet been verified.

The embedded writer relies on Linux directory locks, `fsync` and atomic replacement. It refuses unsafe structures rather than overwriting existing identifiers. After an interrupted write, keep the media files and their hidden `*.immich-cid-journal` records together, rescan the same pair and retry the embedded write to recover it. If the records or media do not match, recovery stops for manual review.

## Petal Maps locations

Connect an Immich account and PostgreSQL database on the home page, then supply your own Petal Maps key with reverse-geocoding access. The [Petal Maps setup Skill](https://github.com/dgh1818/immich_ohos/blob/v2.4.1-ohos-hdr/.agents/skills/immich-ohos-petal-map/SKILL.md) can help obtain and configure a key. Choose media, preview the suggested locations and apply the selected results. Only the current account's country, state and city fields are changed; media files and modification times are not changed. Later metadata extraction by Immich may overwrite these locations. A green database indicator means the latest check succeeded; red means it is disconnected or the check failed.

## Deploy

The recommended setup adds the tool to your existing Immich Compose project. Download [docker-compose.immich.example.yml](docker-compose.immich.example.yml) into that project, copy the Immich server's media mounts, and add to the existing `.env`:

```dotenv
CID_TOOL_MEDIA_PATH=/path/to/your/photos
CID_TOOL_PUID=1000
CID_TOOL_PGID=1000
CID_TOOL_BIND_ADDRESS=127.0.0.1
CID_TOOL_PORT=8765
```

Run `docker compose -f docker-compose.yml -f docker-compose.immich.example.yml up -d`. Set the bind address to your NAS LAN address if another device needs access. The shared project can reuse its database configuration without exposing PostgreSQL publicly. To use Docker Hub instead of GHCR, set `CID_TOOL_IMAGE=docker.io/dgh18/immich-media-tools`; set `CID_TOOL_IMAGE_TAG` to select a version.

For standalone deployment, use [compose.release.yaml](compose.release.yaml). [compose.yaml](compose.yaml) builds from source. See the [Chinese README](README.md) for the complete configuration and recovery details, and the [deployment skill](.agents/skills/immich-media-tools-deploy/SKILL.md) for guided setup.
