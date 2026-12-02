---
name: immich-media-tools-deploy
description: Deploy or update the independent Immich Media Tools web container on a NAS or Docker host, including optional connection to an existing Immich database.
---

# 部署 Immich 媒体工具

本工具用于给外部图库的动态照片写入配对标识，并可选用 Petal Maps 修正地点；它独立于 Immich 服务端。以仓库的 [README](https://github.com/dgh1818/immich-media-tools/blob/main/README.md) 和 Compose 示例为准。

1. 确认用户指定的主机、媒体所在的 NAS 目录、访问方式和是否需要数据库功能。检查是否已有该工具及其状态目录；更新已有实例时沿用其 Compose 项目和持久化挂载，不创建重复实例。缺少必需路径或登录时，请用户提供路径或自行登录，不索取密码文本。
2. 普通独立部署使用 [compose.release.yaml](https://github.com/dgh1818/immich-media-tools/blob/main/compose.release.yaml) 和 `.env.example`：准备单独的工作目录与 `.env`，设置 `MEDIA_PATH`、有权限的 `PUID`/`PGID`、`PORT` 和 `BIND_ADDRESS`，确保 `state/` 可写；默认只绑定 `127.0.0.1`。使用对应主机的 Docker Compose 或 NAS 容器界面部署 `ghcr.io/dgh1818/immich-media-tools:latest`，例如 `docker compose -f compose.release.yaml up -d`。保留已有 `.env`，不要覆盖其他项目的配置。
3. 若用户需要逆地理编码数据库功能，可以按 README 的 [docker-compose.immich.example.yml](https://github.com/dgh1818/immich-media-tools/blob/main/docker-compose.immich.example.yml) 加入现有 Immich Compose 项目，复用现有数据库环境和内部网络；也可以独立部署后在网页填写数据库连接。不要暴露 PostgreSQL 端口或打印密钥。只部署或更新工具服务，不重建 Immich。
4. 确认镜像拉取、容器运行、端口及挂载，打开工具页面让用户自行设置首次登录密码。检查能够浏览选定的媒体目录；如需直接关联 Immich，再连接用户指定的服务器验证。不能访问目录时报告实际挂载与权限，不自动递归更改权限。

保持媒体原件、已有 `state/`、数据库和其他容器；不要使用 `down -v`、删除已有卷或复位密码。版本发布后 `latest` 才更新；仅有 main 构建时使用用户明确选择的版本或 `edge`，不能把本地源码变化当作已发布镜像。媒体写入及数据库地点更新由用户在工具中预览和确认。
