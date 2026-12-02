# Immich 媒体工具

中文 | [English](README_EN.md)

独立的 Docker 网页工具，支持官方 Immich 服务器，无需安装定制版服务器。网页支持中文和英文。

## 功能

- **动态照片配对**：查找并预览同名照片和视频，在同目录或跨目录配对；也支持鸿蒙 4.2 及之前系统的动态照片。
- **Petal Maps 地点更新**：预览照片和视频的地点，并将选中的结果写入 Immich。需要自行提供具有逆地理编码权限的 API Key。

## 在 NAS 部署

推荐加入现有的 Immich 项目，复用媒体挂载和数据库连接：

1. 在浏览器打开 NAS 的 Docker 管理界面，找到 Immich 项目的 YAML 配置。绿联一般在“Docker → 项目 → Immich → Compose配置”，群晖一般在“Container Manager → 项目 → Immich → 详情”。
2. 打开 [Immich 项目 YAML 示例](docker-compose.immich.example.yml)，将其中的 `immich-media-tools` 服务复制到原配置的 `services:` 下，保留原有服务。
3. 在复制的服务中设置媒体和状态目录，以及访问地址。媒体目录填写原 `immich-server` 挂载中的 **NAS 路径**；状态目录用于保存工具设置。可将示例中的 `volumes` 和 `ports` 改成：

   ```yaml
   volumes:
     - "/NAS/照片目录:/media"
     - "/NAS/工具状态目录:/state"
   ports:
     - "NAS局域网IP:8765:8765"
   ```

   把上面的路径和地址替换成实际值，并确保工具运行用户能读写两个目录。数据库服务名、账号、密码和网络应与 Immich 项目一致；原项目使用 `.env` 时，示例可复用其中的数据库配置，否则按原项目的配置填写。
4. 保存并部署更新后的项目。在浏览器打开 `http://NAS局域网IP:8765`，首次使用时设置访问密码。

默认从 `ghcr.io/dgh1818/immich-media-tools:latest` 拉取，也可将镜像改为 `docker.io/dgh18/immich-media-tools:latest`。需要单独部署时，可参考 [独立部署 YAML](compose.release.yaml) 和 [.env.example](.env.example)。

也可以安装并运行 [部署 Skill](.agents/skills/immich-media-tools-deploy/SKILL.md)：`$immich-media-tools-deploy`。AI 会通过浏览器协助你选择 Immich 项目、配置挂载和部署，并按需协助申请 Petal Maps Key。

## 使用

1. **配对动态照片**：选择照片目录和匹配范围，扫描并预览后选择要配对的文件。可以写入媒体文件或生成 XMP 侧车；连接 Immich 后也可直接关联选中的照片和视频。鸿蒙 4.2 及之前系统的动态照片提取后，需将输出文件加入外部图库并扫描。原合体照片会保留。
2. **更新地点**：连接 Immich 和数据库，在“逆地理编码”中填写 Petal Maps API Key，选择媒体并预览地点，确认后写回。以后重新提取元数据时，地点可能被服务器更新。

写入被中断时，请保留媒体和同目录下的隐藏恢复记录，重新扫描同一组文件并重试。HEIC/HEIF 写入后的官方服务器重新导入流程仍待完整验证。
