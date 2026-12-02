---
name: immich-media-tools-deploy
description: Guide users through obtaining a Petal Maps key and deploying the independent Immich Media Tools on a NAS, including adding it to an existing Immich Compose project.
---

# 部署 Immich 媒体工具

本工具用于给外部图库的动态照片写入配对标识，并可选用 Petal Maps 修正地点；它独立于 Immich 服务端，支持官方服务器。以仓库的 [README](https://github.com/dgh1818/immich-media-tools/blob/main/README.md) 和 Compose 示例为准。NAS 操作全程使用用户的本地浏览器及其页面，不使用 SSH、终端或绕过页面的接口；先查看已有浏览器和登录状态。需要登录时询问用户使用浏览器已保存的凭据还是自己登录，验证码和手动输入交给用户；不要索取或输出密码、令牌、Key 和数据库凭据。

在 Codex 中先检查顶层 `mcp__cua_repl.js` 是否可用；首次调用或重置后只执行 `await cua.getState()`，根据返回的浏览器和标签清单选择用户指定或已登录的本机浏览器，再按返回的文档使用 `cua.getTab(...)` 或 `cua.createBrowserTab(...)`。`functions.exec` 的 `ALL_TOOLS` 不包含所有顶层工具，不能仅因其中没有浏览器而声称不可用。其他客户端使用其提供的本地浏览器工具。

1. 启动后确认用户要动态照片配对、地点修正或两者，以及 NAS 地址和访问方式；媒体目录先按步骤 4 从现有项目查找，不要求用户预先填写。需要地点修正或用途尚不明确时，用客户端提供的交互式选择工具询问：“你已有 Petal Maps API Key 吗？请不要在这里输入 Key。”选项为“已有，测试现成 Key”“没有，协助申请”“只配对动态照片”。Codex 中有 `request_user_input_async` 时使用它；其他客户端没有选择工具时通过聊天询问。用户已经说明的答案不要重复问，等待需要的回答后再执行对应步骤。只配对动态照片无需 Key。
2. 有现成 Key 时优先复用并测试逆地理编码，不要求用户在问答或聊天中提供密钥；已有工具可在网页测试，尚未部署且没有可用的网页测试入口时，部署后立即通过步骤 7 测试。检查是否已有工具及状态目录；更新时沿用原项目和持久化挂载，不创建重复实例。查找现有 Immich 项目，用项目名、容器名和镜像请用户确认；不确定时请用户提供名称。
3. 需要地点修正且没有现成 Key 时，使用或阅读 [Petal Maps 申请 Skill](https://github.com/dgh1818/immich_ohos/blob/v2.4.1-ohos-hdr/.agents/skills/immich-ohos-petal-map/SKILL.md)，协助用户登录华为开发者平台、确认或创建项目和应用、检查 Site API 能力并获取 API Key；衔接时保留用户已给出的回答。已有 Key 测试失败时，先排查权限、限制、额度和网络，再按用户选择开通服务或申请新 Key。如果已有同时支持地图和逆地理编码的 Key，可以共用；分别验证，不要误用 Client Secret 或静态图签名密钥。
4. 如果用户尚未指定部署方式，以交互问答提供“加入现有 Immich 项目（推荐）”和“独立部署”两个选项，优先推荐前者：可复用现有挂载与网络，地点修正还可复用数据库配置。用户选择加入时，绿联通常进入“Docker → 项目 → 已确认的项目 → Compose配置”，群晖进入“Container Manager → 项目 → 已确认的项目 → 详情 → YAML Configurations”，以实际界面为准。参考 [docker-compose.immich.example.yml](https://github.com/dgh1818/immich-media-tools/blob/main/docker-compose.immich.example.yml)：在原有 `services:` 下加入 `immich-media-tools` 服务，不重复添加顶层 `services:` 或覆盖已有服务；核对真实数据库服务名、内部网络及原 `.env` 的数据库变量，并设置媒体和可写状态目录、运行用户、端口与监听地址。默认 `127.0.0.1` 不能从其他设备访问；需要局域网访问时按用户选择绑定 NAS 局域网地址或使用反向代理。不要暴露 PostgreSQL 端口。

   不论加入现有项目还是独立部署，都先在浏览器里读取已确认的 `immich-server` 的 `volumes` 和 Immich 外部图库路径，找出对应媒体挂载并展示候选，让用户选择；将选中挂载的 NAS **源路径**复制到工具配置，单目录使用 `CID_TOOL_MEDIA_PATH` 并挂载到 `/media`。解析 `${UPLOAD_LOCATION}` 等变量及相对路径时，以该项目实际使用的 `.env` 和 Compose 目录为准；若源是 Docker 命名卷，复用原卷而不当成 NAS 绝对路径，独立项目须确认实际卷名并声明为外部卷，避免创建同名新卷。不要把 Immich 容器内路径误当成 NAS 源路径，也不要把数据库、配置文件或无关挂载一并复制。若有多个所选媒体目录，可分别挂载到 `/media` 的不同子目录，替换单目录的 `/media` 挂载，确保工具能从 `/media` 浏览；需要写入配对信息时检查工具容器对这些目录的写权限，不修改 Immich 原有挂载或擅自更改权限。只有无法判断或没有合适挂载时，才请用户提供 NAS 媒体目录。
5. 用户选择独立部署时，使用 [compose.release.yaml](https://github.com/dgh1818/immich-media-tools/blob/main/compose.release.yaml) 和 `.env.example`，在 NAS 容器界面创建独立项目并填写相应路径与网络；需要地点修正时再按实际网络在网页配置数据库连接。两种方式都保留原配置、现有工具状态及其他容器。如果 NAS 页面只能重新部署整个项目，先说明实际影响及停机范围，不能保证仅重建工具。
6. 两种部署方式默认拉取 `ghcr.io/dgh1818/immich-media-tools:latest`；用户选择 Docker Hub 时，设置 `CID_TOOL_IMAGE=docker.io/dgh18/immich-media-tools`，拉取地址为 `docker.io/dgh18/immich-media-tools:latest`，首次双端发布成功后才可用。需要固定版本时用 `CID_TOOL_IMAGE_TAG` 指定标签，镜像名本身不附带标签。核对镜像、服务、端口和挂载；打开工具页面，让用户设置首次登录密码，再通过“连接 Immich”连接指定服务器。验证可浏览已挂载的文件夹；自动匹配图库路径有前提，失败时按页面提示配置路径，不自动更改目录权限。
7. 需要地点修正时，在工具网页打开“逆地理编码”，检查数据库配置并点击“连接数据库”，让用户在 `Petal Maps API Key` 字段填写 Key 并保存。选择一张带坐标的媒体预览地点，确认 API 成功；预览会消耗对应额度，不会写入地点。由用户审阅后再选择是否写回；Key 保存在工具的持久化状态目录，不需要改 Immich 服务端配置。

保持媒体原件、已有 `state/`、数据库和其他容器；不要使用 `down -v`、删除已有卷或复位密码。版本发布后 `latest` 才更新；仅有 main 构建时使用用户明确选择的版本或 `edge`，不能把本地源码变化当作已发布镜像。媒体写入及数据库地点更新由用户在工具中预览和确认。
