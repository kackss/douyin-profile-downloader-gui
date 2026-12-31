# 抖音博主批量下载器 · Windows 图形界面

把博主的一条公开视频链接或主页链接粘贴到窗口，设置数量，点击「开始下载」。界面调用 [jiji262/douyin-downloader](https://github.com/jiji262/douyin-downloader) 的现有 CLI 完成作品查询与下载；本仓库只提供本地界面、安装和记录整理，不包含视频或登录信息。

## 功能

- 支持 `douyin.com/video/...`、带 `modal_id` 的作品链接、`v.douyin.com/...` 分享短链和博主主页链接。
- 从作品元数据识别作者，再下载该博主最新发布的作品；默认上限为 30 条，可在界面修改。
- 按博主昵称建立目录，视频文件名尽量保留标题和作品 ID；上游的增量记录会跳过重复下载，失败请求最多重试 3 次。
- 每次任务结束后核对磁盘文件，用 FFprobe 检查视频流，生成 `video_list.csv` 和 `download_report.md`。上游 SQLite 数据库保留下载历史。
- 如需登录，点击「登录抖音」，在打开的抖音官方页面自行完成登录，然后回界面点击「登录完成，保存」。登录会话只保存在本机克隆目录内。

实际可下载数量取决于作品可见性、账号权限和抖音平台限制。程序不会绕过验证码或访问限制，也不会保证凑满输入数量。请只保存你有权访问和使用的内容，并遵守平台规则及作者权益。

## 安装与运行

适用 Windows 10/11。需要 Git、Python 3.10+ 和网络连接。双击 `安装依赖.cmd`，脚本会克隆上游项目到本仓库内的 `douyin-downloader/`，创建独立 Python 环境，安装依赖与 Playwright Chromium；如系统有 `winget`，还会尝试安装 FFmpeg/FFprobe。安装完成后双击 `启动下载器.cmd`。

若自动安装 FFmpeg 失败，请自行安装 FFmpeg 并确保 `ffprobe` 能在终端运行。`D:` 盘存在时，下载目录为 `D:\DouyinVideos\博主名称\`；没有 `D:` 盘时，为当前用户的 `Videos\DouyinVideos\博主名称\`。

若 Windows 提示禁止运行安装脚本，请先检查本仓库脚本内容，再在 PowerShell 中运行 `powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1`。该参数仅对这次 PowerShell 进程生效。

## 使用

1. 复制该博主的一条视频分享链接，粘贴到界面第一栏。主页链接也可以。
2. 设置下载数量，点击「开始下载」。若作者信息需要登录，按界面提示完成官方登录后重试。
3. 任务结束后查看博主文件夹：视频文件、`video_list.csv` 和 `download_report.md` 都在同一层。下载历史在下载根目录的 `dy_downloader.db`。

再次下载时可直接换链接。程序会重新使用上游的增量下载记录。运行日志会显示失败或受限原因。

## 项目说明

本界面不修改上游核心下载代码。批量下载、短链解析、重试、增量记录和登录获取由 [上游项目](https://github.com/jiji262/douyin-downloader) 提供；其源码与 MIT 许可证在安装时克隆的目录中。界面代码也采用 MIT 许可证，见 [LICENSE](LICENSE)。

本仓库不会提交 `config.yml`、`last_input.txt`、Cookie、数据库或视频文件；对应规则见 `.gitignore`。
