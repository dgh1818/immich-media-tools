# Immich 媒体工具

中文 | [English](README_EN.md)

这是一个独立的 Docker Web 工具，提供动态照片配对和 Petal Maps 逆地理编码覆盖，不需要修改 Immich 服务端代码。首次打开网页时自行设置工具访问密码。

发布镜像地址：`ghcr.io/dgh1818/immich-media-tools:latest` 和 `docker.io/dgh18/immich-media-tools:latest`。默认使用 GHCR；Docker Hub 镜像需在首次双端发布成功后才能拉取。两个 Compose 示例都可以通过 `CID_TOOL_IMAGE=docker.io/dgh18/immich-media-tools` 切换来源，通过 `CID_TOOL_IMAGE_TAG` 指定版本，例如 `v1.0.0` 对应的 `1.0.0`；镜像名中不要附带标签。

在 GitHub 发布 Release 时，Actions 会先运行测试，再构建并推送 `linux/amd64` 和 `linux/arm64` 镜像到两个仓库。GitHub 仓库需要配置 `DOCKERHUB_USERNAME` 和具有推送权限的 `DOCKERHUB_TOKEN` 两个 Actions secrets；`main` 的开发构建只更新 GHCR 的 `edge`。

## 动态照片配对

选择文件夹后，可按同目录或跨目录查找主文件名相同的照片和视频，并在网页里预览和选择。每对文件使用一个相同的 UUID，供官方 Immich 的 `ContentIdentifier` 匹配逻辑读取。

页面还可配对鸿蒙 4.2 及之前系统的动态照片：预览后将照片和视频提取到原目录下的 `Immich-Moving-Photos/文件主名/`，并写入相同的配对标识。原合体文件不变，输出目录已存在时不会覆盖；生成文件保留原修改时间。支持 `IMG_日期_时间[_数字].jpg` 文件名及其 `_LIVE` 后缀。已有 XMP 或 MPF 的 JPEG 和不支持的 MP4 结构会跳过。将输出目录纳入外部图库并扫描后，官方服务器才会导入新的文件并读取标识；这一步不会自动删除或替换原合体文件。

- **写入媒体文件**：把标识嵌入 JPEG、HEIC 或 HEIF 照片及 MP4 视频，保留原修改时间。照片需要生成临时副本；HEIC/HEIF 使用 ExifTool 合并现有 XMP，支持的 MP4 在文件末尾追加少量元数据，不重新编码视频。照片或视频存在多个硬链接、已有 XMP 或 MPF 的 JPEG、已有 XMP 的视频，或不支持的 MP4 布局会跳过。HEIC/HEIF 内嵌写入需要 ExifTool 13.49 或更新版本，发布镜像使用 13.64。必须有权限保留两份文件的原修改时间；在 Linux 上，照片和视频归不同用户所有时，普通容器用户可能无法做到，工具会跳过该组，可使用侧车方式或由管理员调整容器用户和文件权限。
- **单独生成 XMP**：创建与每个媒体文件对应的 `.xmp` 侧车，不改媒体本身；移动或备份时需一同保留。
- 已有标识或侧车的文件不会被覆盖。同名不等于同一张动态照片，写入前请预览确认；跨目录有多个同名候选时需要逐一选择。

页面的“操作日志”显示扫描、配对写入、关联和地点处理结果；日志保存在当前浏览器标签页，可手动清空，退出登录时清除。

内嵌写入依赖 Linux 文件系统的目录锁、文件及目录 `fsync` 和原子替换；不支持这些操作时会停止写入。请避免多个不同版本的工具或其他程序同时修改媒体，并确保存储设备和网络文件系统实际遵守同步语义。目录锁是协作锁，无法阻止不遵守锁的程序或用户修改文件；工具只对原视频头尾各最多 64 KiB 做校验，并不读取整段视频，也无法识别所有这种并发修改。

内嵌写入被强制中断后，保留照片、视频以及同目录下的隐藏 `*.immich-cid-journal` 恢复记录，不要移动或删除它们。重新扫描，核对并选择原来的同一组文件，再选择“写入媒体文件”：照片尚未替换时会先回退视频，再重新写入；照片已经替换时会完成恢复并返回上次使用的 CID。恢复记录或媒体内容不匹配、硬链接数变化时会停止并保留记录，需人工核查。中断可能留下隐藏的 `.照片名.immich-*` 临时照片副本或 `.immich-cid-journal-*` 临时记录；确认工具未运行且没有对应恢复记录后可人工清理。此前版本产生的未记录中断无法由本机制自动恢复。

写入后，连接 Immich 并选择自动关联，即可只关联选中的照片和视频，不需要运行全图库元数据作业。媒体修改时间不变时，外部图库定时扫描通常不会自动发现新增的标识；直接关联也不会立即把 CID 写入 Immich 的元数据表。以后重新导入时，官方 Immich 可以读取内嵌或侧车中的标识重新配对。

该行为已使用官方 Immich v3.4.2 和真实华为照片、视频的副本验证：照片或视频先导入都能配对；直接关联接口无需触发元数据提取。此测试不能证明苹果照片或鸿蒙图库也会识别这些 XMP。

HEIC／HEIF 内嵌标识已用 Immich 所用的 ExifTool 验证读取；完整的官方服务器重新导入流程仍需单独验证。

## Petal Maps 逆地理编码覆盖

网页首页的“逆地理编码”工具从当前登录账户中列出带坐标的媒体，可选择全库或主界面指定的外部图库文件夹。需要自行提供具备逆地理编码权限的 Petal Maps API Key；没有 Key 时，可使用 [Petal Maps 配置 Skill](https://github.com/dgh1818/immich_ohos/blob/v2.4.1-ohos-hdr/.agents/skills/immich-ohos-petal-map/SKILL.md) 引导申请。填写 Key、选择媒体并**预览**新地点；确认后，工具定向更新 Immich 数据库里的国家、省和城市。相同坐标的结果在当前会话复用，以减少 API 请求。数据库状态会定期检查，绿色表示最近一次检查连接成功，红色表示未连接或检查失败。网页右上角可切换中文和英文。

官方 Immich API 不支持直接改写上述三个字段，因此此功能需要连接 Immich PostgreSQL。**推荐将工具加入同一个 Compose 项目**，通过内部网络连接数据库并复用现有 `.env` 中的 `DB_USERNAME`、`DB_DATABASE_NAME` 和 `DB_PASSWORD`。数据库不需要向局域网开放端口，也不需要在网页重复填写密码。

工具只处理当前 Immich 登录账户下选中的资产，不启动全图库元数据分析，不修改媒体文件。数据库更新会触发 Immich 自身的更新时间及同步标识；如服务器以后重新提取该资产元数据，地址可能再次被服务器的逆地理编码结果覆盖。

### Compose 示例

假设 Immich 项目位于 `/opt/immich`，把 [docker-compose.immich.example.yml](docker-compose.immich.example.yml) 下载到该目录。在 Immich 现有 `.env` 中增加：

```dotenv
CID_TOOL_MEDIA_PATH=/path/to/your/photos
CID_TOOL_PUID=1000
CID_TOOL_PGID=1000
# 仅允许本机访问；需要局域网访问时改成 NAS 的局域网 IP
CID_TOOL_BIND_ADDRESS=127.0.0.1
CID_TOOL_PORT=8765
# 如果 database 使用自定义 Compose 网络，填数据库服务所用的网络名：
# CID_TOOL_DB_NETWORK=mynet
```

`CID_TOOL_MEDIA_PATH` 是 NAS 上要供工具浏览的照片目录。连接 Immich 时通常无需填写图库路径：首次关联动态照片时，工具查找当前账号已导入的同名文件，校验照片和视频的完整内容，再自动确定路径；按文件夹筛选地点时也会用已导入文件识别路径。校验只读取文件，不修改媒体或修改时间，但需要通过 Immich 下载一次用于识别的原文件。

如果文件尚未导入、存在多个候选、两个容器中的相对目录结构不同，或服务器返回了转换后的原图而导致校验失败，可在连接设置的高级选项中手动填写 Immich 容器中与本工具 `/media` 对应的路径。`CID_TOOL_PUID` / `CID_TOOL_PGID` 应使用有权限访问该目录和状态目录的用户。既有 Immich `.env` 中的数据库变量继续由 Immich 本身使用，不要复制密码到 README 或网页。

工具只能扫描已挂载且有读取权限的目录。扫描时如有子目录无法读取，页面会提示目录名称，请检查挂载和运行用户权限；没有挂载到工具的图库需要先在 Compose 中增加相应挂载。

首次启动前创建示例默认的 `immich-media-tools-state` 目录，并确保上述运行用户可以读写它；也可以用 `CID_TOOL_STATE_PATH` 指定已有的可写状态目录。

**通过 NAS 网页加入现有项目：**登录绿联 NAS 后进入“Docker → 项目 → Immich 项目 → Compose配置”；群晖可进入“Container Manager → 项目 → Immich 项目 → 详情 → YAML Configurations”，页面名称以实际版本为准。将示例中的 `immich-media-tools` 服务添加到现有 `services:` 下面，不要重复添加顶层 `services:` 或覆盖现有服务；在现有项目实际使用的 `.env` 中增加上面的配置，并检查数据库服务名、网络、媒体及状态目录。默认的 `127.0.0.1` 只能从 NAS 本机访问，需要其他设备访问时可改为 NAS 的局域网地址或使用反向代理。NAS 的重新部署可能影响整个项目，请先查看界面说明和实际变更。

在 Immich 项目目录运行：

```sh
docker compose -f docker-compose.yml -f docker-compose.immich.example.yml up -d --no-deps immich-media-tools
```

标准 Immich Compose 的数据库服务名是 `database`，内部端口为 `5432`。如果你的项目更改了服务名，请修改示例中的 `CID_DB_HOST`；如果数据库在自定义网络，设置 `CID_TOOL_DB_NETWORK` 为原 Compose 文件中声明的网络名。以后用 Compose 管理该组合时也要带上两个 `-f` 文件。更新时先运行 `docker compose -f docker-compose.yml -f docker-compose.immich.example.yml pull immich-media-tools`，再执行上面的命令，不需要重建 Immich 服务。

容器有权更新所连接数据库；应妥善保管工具访问密码，只在可信网络使用，跨不可信网络访问时通过 HTTPS 反向代理。网页输入的 Petal Maps Key 保存在持久化目录的 `/state/.env`（文件权限 `0600`），页面不回显密钥；Immich 密码和网页输入的数据库密码不写入配置文件。Compose 提供的数据库密码仍由 Docker 作为容器环境变量管理。`state/` 还保存工具密码的哈希，更新或重建容器时需保留。

打开工具网页后，先设置工具访问密码，并通过“连接 Immich”登录自己的服务器。选择“逆地理编码”，确认数据库配置后点击“连接数据库”，再在 `Petal Maps API Key` 中填写并保存有逆地理编码权限的 Key。选择一张带坐标的媒体并预览结果；预览会调用华为服务，但不会写入地点。确认结果后再决定是否写回。

## 单独运行

单独部署时，复制并编辑 `.env.example` 后可使用发布镜像：

```sh
cp .env.example .env
mkdir -p state
docker compose -f compose.release.yaml up -d
```

单独运行时，若也要使用逆地理编码覆盖，需要保证容器能访问 Immich PostgreSQL，并在网页填写对应连接信息。默认数据库端口为 `5432`；Immich 网址无法推断数据库密码或 Docker 内部地址。

## 让 AI 部署

在 Codex 中将本仓库作为工作区打开，或先安装 [部署 Skill](.agents/skills/immich-media-tools-deploy/SKILL.md)，然后选择或运行 `$immich-media-tools-deploy`。支持 Agent Skills 的其他客户端可按各自方式选择该 Skill。Skill 会引导 AI 以交互问答方式询问是否已有 Petal Maps Key：有则测试和复用，没有则协助申请；只配对动态照片无需 Key。请在工具网页输入 Key，不要在问答或聊天中发送密钥。

AI 会通过浏览器协助部署，并按需将工具加入现有 Immich 项目；首次登录密码在工具网页设置。申请 Key 的具体步骤见 [Petal Maps 申请 Skill](https://github.com/dgh1818/immich_ohos/blob/v2.4.1-ohos-hdr/.agents/skills/immich-ohos-petal-map/SKILL.md)。
