# Immich Media Tools

[中文](README.md) | English

An independent Docker web app that works with the official Immich server. The interface supports English and Chinese.

## Features

- **Moving photos:** Find and preview matching photos and videos, then pair them within or across folders. Moving photos from HarmonyOS 4.2 and earlier are also supported.
- **Petal Maps locations:** Preview and update locations in Immich. You must provide your own API key with reverse geocoding access.

## Deploy on a NAS

Adding the tool to your existing Immich project lets it reuse the media mounts and database connection:

1. Open your NAS Docker management page and find the Immich project's YAML configuration. On UGREEN, look under “Docker → Projects → Immich → Compose configuration”; on Synology, use “Container Manager → Projects → Immich → Details”.
2. Open the [Immich project YAML example](docker-compose.immich.example.yml) and copy its `immich-media-tools` service under the existing `services:` section. Keep the other services.
3. Set the media and state folders and the address. For the media folder, use the **NAS path** from an existing `immich-server` mount; the state folder stores tool settings. For example, replace `volumes` and `ports` with:

   ```yaml
   volumes:
     - "/NAS/photos:/media"
     - "/NAS/tool-state:/state"
   ports:
     - "NAS-LAN-IP:8765:8765"
   ```

   Replace the paths and address with your own, and make sure the tool's user can read and write both folders. The database service name, credentials and network must match your Immich project. The example can reuse settings from the project's existing `.env`; otherwise, use the database settings already configured in the project.
4. Save and deploy the updated project. Open `http://NAS-LAN-IP:8765` in a browser and set an access password on first use.

The default image is `ghcr.io/dgh1818/immich-media-tools:latest`; you can use `docker.io/dgh18/immich-media-tools:latest` instead. For a standalone deployment, see [compose.release.yaml](compose.release.yaml) and [.env.example](.env.example).

You can also install and run the [deployment Skill](.agents/skills/immich-media-tools-deploy/SKILL.md): `$immich-media-tools-deploy`. An AI assistant can then use your browser to select the Immich project, configure mounts, deploy the tool, and help obtain a Petal Maps key if needed.

## Use

1. **Pair moving photos:** Choose a media folder and matching scope, scan, preview, and select the files. Write pairing information to the media or create XMP sidecars. After connecting to Immich, you can also link selected pairs directly. For HarmonyOS 4.2 and earlier, add the extracted files to an external library and scan it. The original combined photo is preserved.
2. **Update locations:** Connect to Immich and its database, enter your Petal Maps API key under “Reverse geocoding”, select media, and preview the locations before applying them. A later metadata extraction may update the locations again.

If writing is interrupted, keep the media and hidden recovery records together, then rescan and retry the same pair. Full official-server reimport of HEIC/HEIF after embedded writing has not yet been verified.
