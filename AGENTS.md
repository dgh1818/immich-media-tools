# Immich 媒体工具：给 AI 的说明

这是独立于 Immich 的 Docker Web 工具，不要求用户安装定制版服务端。部署和更新请使用 [.agents/skills/immich-media-tools-deploy/SKILL.md](.agents/skills/immich-media-tools-deploy/SKILL.md)，并先阅读 [README.md](README.md) 了解当前功能与 Compose 示例。

- 保留已有的媒体目录、`state/`、Immich 容器和数据库。部署新工具不需要重建 Immich；更新时确认实际使用的 Compose 项目和持久化目录。
- `compose.release.yaml` 使用已发布镜像；`compose.yaml` 从当前源码构建。`docker-compose.immich.example.yml` 用于接入已有 Immich Compose 项目和 PostgreSQL。按用户需求选择，不要同时创建重复实例。
- 媒体必须先挂载到工具容器且具备所需权限，才能扫描或写入；自动关联前确认媒体属于当前 Immich 账号且已导入外部图库。不要因为扫描不到就自动改权限或覆盖原文件。
- 工具的首次密码由用户在网页设置；不要在文档、日志或聊天中记录密码、API Key、令牌和数据库凭据。逆地理编码的数据库写入和媒体元数据写入应由用户在网页预览并选择。
- 需要申请 Petal Maps Key 时，按部署 Skill 衔接华为开发者平台的浏览器申请流程；只配置本工具时不修改 Immich 服务端的地图设置。
- 逆地理编码需要数据库连接；单独部署时通过网页配置，合并部署时可复用既有 Compose 环境。不要开启数据库公网端口来简化连接。
