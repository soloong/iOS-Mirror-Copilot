# Mirror Copilot for iOS

[![iPhone regression](https://github.com/soloong/iOS-Mirror-Copilot/actions/workflows/iphone.yml/badge.svg?branch=main)](https://github.com/soloong/iOS-Mirror-Copilot/actions/workflows/iphone.yml)

[English](README.md) · 简体中文 · [Android 版](https://github.com/soloong/Android-Mirror-Copilot) · [Glama](https://glama.ai/mcp/servers/soloong/iOS-Mirror-Copilot) · [MCP Registry](https://registry.modelcontextprotocol.io/?q=ios-mirror-copilot)

在 Mac 上查看 iPhone、iPad 画面，用 OCR 和控件树检查页面，让 AI Agent 通过 MCP 或 CLI 复用同一条投屏连接。可录制桌面操作、生成用例、添加断言、回放并对比验证耗时。

**0.2.0 开发预览版** · 原生 macOS 中文界面，支持本地中英文 OCR。

[首次连接](#构建与首次连接) · [接入 Agent](#接入-agent) · [模拟器回归](#iphone-模拟器回归)

![读取画面、授权点击、验证并回放](docs/agent-replay.gif)

**模拟器测试动画示意** · [查看 GitHub Actions 原始结果](https://github.com/soloong/iOS-Mirror-Copilot/actions/runs/52884902814)。在 iPhone 14 模拟器上，Lite 拒绝点击，授权后的 Full 将 Ready 切换为 Passed。回放一次后恢复 Ready。图中耗时来自这一次运行。

![首次连接界面预览](docs/desktop.png)

## 构建与首次连接

在 macOS 15 上准备 Swift 6 命令行工具。首次构建联网下载并校验固定版本的 Python 和 WebDriverAgent。构建后的应用已携带运行环境，无需另外安装 Appium、Node.js、Python 或 iproxy。

```sh
git clone https://github.com/soloong/iOS-Mirror-Copilot.git
cd iOS-Mirror-Copilot
bash build.sh
open "build/Mirror Copilot for iOS.app"
```

本地构建采用临时签名。可将应用拖进「应用程序」。没有设备也可以点击「打开图片」识别 PNG 或 JPEG，结果只在当前窗口展示。

- **已有 WDA** 时，选择 USB 设备或本机 localhost，点击「连接设备」。服务端口为 8100，MJPEG 端口为 9100。视频不可用时会尝试连续截图。建议独占 WDA，避免与其他自动化工具争用。
- **首次使用真机** 时，安装并打开 [Xcode](https://apps.apple.com/app/xcode/id497799835)，添加 Apple 账号。解锁设备、连接 USB 并信任电脑。iOS 16 及以上还需开启开发者模式。
- **准备 WDA** 时，点击「刷新环境」，有多个开发团队时选择 Team ID。确认后应用通过 Xcode 自动配置签名、安装并启动 Runner。此步骤可能向 Apple 注册设备并更新描述文件。成功后点击「连接设备」。无需打开 WDA 工程手改签名，也不会修改全局 Xcode 路径。
- **排查问题** 时，查看本机的 `~/Library/Application Support/iOSMirrorCopilot/setup.log`。分享日志前请移除设备和账号信息。

## 接入 Agent

**只读扩展** — 先运行桌面应用，在支持 MCPB 和 Node.js 18+ 的客户端中导入 [Releases](https://github.com/soloong/iOS-Mirror-Copilot/releases) 里的 Lite 扩展。它连接本机应用，不能发送手势。也可以执行 `python3 -B mcpb/build.py`，从 `build/` 目录导入生成的 `.mcpb` 文件。

点击「接入 MCP」复制当前应用的配置。以 Codex 为例，按实际安装位置填写绝对路径。

```toml
[mcp_servers.ios_copilot]
command = "/Applications/Mirror Copilot for iOS.app/Contents/MacOS/ios-copilot"
args = ["mcp", "--lite"]
```

Lite 提供 15 个只读工具。去掉 `--lite` 可加载全部 27 个工具。只有在桌面端点击「开启自动测试」后才能控制设备，授权最长 15 分钟。切回观看模式或断开连接时撤销，已经发出的操作可能执行完成。性能归档和追踪需要单独授权。

可先这样要求 Agent：

> 先调用 mirror_capabilities 确认设备和权限。用 mirror_ocr 读取标题，再用 mirror_ui_state 查看是否有「完成」按钮。只报告结果，不点击。

需要回归测试时：

> 帮我录制接下来在桌面投屏区的两次操作。生成计划后加上「保存成功」文字断言，等我审查确认后再执行，最后导出验证结果。

## CLI 与回归

```sh
build/ios-copilot tools
build/ios-copilot status
build/ios-copilot ocr
build/ios-copilot find 设置
build/ios-copilot screenshot -o screen.png
build/ios-copilot call mirror_wait_visual '{"conditions":[{"ui":"完成"}],"timeout_ms":3000}'
```

坐标基于原始投屏帧左上角，程序自动换算为 XCTest 点坐标。缩小的预览图坐标不能直接用于操作。自动测试模式支持 tap、swipe、send-text 和 click-text。请勿发送密码。

1. 打开测试应用，在「自动化」中填写前台 Bundle ID。点击「录制」，在画面上操作，再点击「生成用例」。只记录成功的投屏手势，不录入文本或实体触屏。
2. 审查步骤，按需在导出的 JSON 步骤里加入 `"expect":{"conditions":[{"ocr":"保存成功"}]}`。没有断言时只标记为未验证。
3. 恢复起始状态再回放。前台应用变化或断言失败时停止。单次最多 100 步、1000 轮、10 分钟，以先达到的限制为准。
4. 用返回的 run_id 查询进度，下一次运行前先导出当前报告。

```sh
build/ios-copilot regression-start plan.json --rounds 2 --confirm
build/ios-copilot profile-status RUN_ID
build/ios-copilot profile-report RUN_ID -o first.json
build/ios-copilot regression-compare first.json second.json
```

对比要求用例、设备标识和轮数一致。验证耗时中位数同时增加超过 100 毫秒和 20% 时提示退化。该指标包含收帧、前台检查和识别耗时。版本标签需自行记录，localhost 模式请避免在两次测试间更换设备。

## iPhone 模拟器回归

在装有完整 Xcode 的 Mac 上运行 `bash Tests/iphone.sh`。如果没有 iOS 运行时，可在 Xcode 设置的 Components 中安装，或运行 `xcodebuild -downloadPlatform iOS`。确保 8100 和 9100 端口空闲。可用 `DEVELOPER_DIR` 指定 Xcode 路径。

测试脚本会新建临时 iPhone，启动 WDA 和[项目自带的 UIKit 测试应用](Tests/iPhone/main.m)，验证投屏、OCR、控件树及权限隔离。应用初始显示 **Ready**，通过 Full MCP 点击后显示 **Passed**，回放录制的手势后应恢复 **Ready**。撤权后再次点击应被拒绝。

结束时只清理本轮临时设备。成功后可查看 `build/iphone.json`。[GitHub Actions](.github/workflows/iphone.yml) 在分支推送、拉取请求和手动触发时执行同一套测试。USB 传输、真机签名和硬件时延需要单独评估。

## 性能与隐私

「性能」面板可采样前台进程 PID、WDA 请求耗时和主机收帧情况。授权归档后，可为 Xcode 支持的 USB 目标请求 Time Profiler 追踪。本版尚未从追踪自动提取 CPU 或内存占比。报告目录为 `~/Library/Application Support/iOSMirrorCopilot/Reports`。

本机同一用户下的进程可以访问本地套接字并共用当前授权。请只连接可信客户端。Agent 可能把工具返回的画面、控件或文字交给所选模型服务。请勿对公网开放 WDA，测试结束后断开连接。

本版沿用 Android 版的主要工具名和通用用例结构，目前只支持 main 窗口。ADB、APK 和 Perfetto 等专属工具未引入。测试命令见 [英文文档](README.md#tests)。

原创代码采用 [MIT 许可证](LICENSE)，允许个人和商业使用。[第三方说明](THIRD_PARTY.md)。
