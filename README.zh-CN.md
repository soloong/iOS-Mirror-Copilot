# Mirror Copilot for iOS

[Windows 和 Linux 便携界面](portable/README.md#中文) · 连接已有 WDA，支持查看画面、截图、点击与滑动。模拟器继续运行在 Mac 上。

[Windows x64 查看器](https://github.com/soloong/iOS-Mirror-Copilot/releases/download/v1.1.0/Mirror-Copilot-for-iOS-windows-x64.zip) · [Linux x64 查看器](https://github.com/soloong/iOS-Mirror-Copilot/releases/download/v1.1.0/Mirror-Copilot-for-iOS-linux-x64.zip)

解压后双击启动，连接已有的 WebDriverAgent 即可观看。手动授权后可点击、滑动。OCR、CLI、MCP 和网速限制需使用 Mac 版。

[![M8ven Score](https://m8ven.ai/badge/mcp/soloong-ios-mirror-copilot-wkjscv?v=6b376848a7713ee2f434784fc20f93d9c2a34d48020e992e8f2832ee)](https://m8ven.ai/mcp/soloong-ios-mirror-copilot-wkjscv?s=readme) · [Lite MCP JSON](mcpb/catalog.json) · [Full MCP JSON](docs/tools.json)

[![iPhone regression](https://github.com/soloong/iOS-Mirror-Copilot/actions/workflows/iphone.yml/badge.svg?branch=main)](https://github.com/soloong/iOS-Mirror-Copilot/actions/workflows/iphone.yml)

[English](README.md) · 简体中文 · [Android 版](https://github.com/soloong/Android-Mirror-Copilot) · [Glama](https://glama.ai/mcp/servers/soloong/iOS-Mirror-Copilot) · [MCP Registry](https://registry.modelcontextprotocol.io/?q=ios-mirror-copilot)

**点击发送成功，界面真的变了吗？** 在 Mac 上投屏 iPhone、iPad 或模拟器。手动操作后，让 AI Agent 用 OCR 和控件树核对结果。需要自动点击时再开启自动测试。

[下载 Apple 芯片 Mac 版](https://github.com/soloong/iOS-Mirror-Copilot/releases/download/v1.1.0/iOS-Mirror-Copilot-1.1.0-macOS-arm64.zip) · [下载只读 Lite MCPB](https://github.com/soloong/iOS-Mirror-Copilot/releases/download/v1.1.0/ios-mirror-copilot-1.1.0.mcpb) · [版本说明](https://github.com/soloong/iOS-Mirror-Copilot/releases/tag/v1.1.0)

解压后将应用拖入「应用程序」。安装包使用临时签名，未经 Apple 公证。如果 macOS 拦截，可按下文从源码构建。Lite 扩展需要桌面应用和 Node.js 18+。

**为什么上滑后第一次点击会失败？** AI Agent 用 OCR 复现双端示例的故障，对照发现按钮误把文案当成状态，改用布尔值后自动回归。预热后做了 8 组配对测试，双端从串行改为并行，回归耗时中位数从 3.89 秒降到 2.95 秒，缩短 **24.1%**。

[▶ 中文 · 60 秒](https://cdn.jsdelivr.net/gh/soloong/iOS-Mirror-Copilot@e006c82/docs/first-tap/ZH.mp4) · [▶ English · 60 s](https://cdn.jsdelivr.net/gh/soloong/iOS-Mirror-Copilot@e006c82/docs/first-tap/EN.mp4) · [案例、补丁与实测记录](docs/regression-demo.md)

[![先上滑，再点击一次。示例页应该显示 Passed，却回到了 Ready。看两端修复前后的实测帧。](docs/replay-zh.gif)](https://cdn.jsdelivr.net/gh/soloong/iOS-Mirror-Copilot@e006c82/docs/first-tap/ZH.mp4)

**[生成 Lite 配置](docs/lite_setup.py)** · 在仓库根目录运行 `python3 docs/lite_setup.py codex`。其他客户端可选 `json` 或 `vscode`。将输出的条目合并到已有配置并重新加载。脚本只核对工具列表，不写配置，不操作设备。

![Mirror Copilot for iOS 桌面窗口，左侧为 iPhone 14 模拟器地图投屏，右侧为识别面板](docs/maps-desktop.jpg)

在 iPhone 14 模拟器上打开地图后，可直接在投屏画面框选区域，通过右侧面板识别文字、读取控件树或对比画面变化。

### 1.0 新功能

右侧面板集中展示 OCR、视觉断言、回放、性能和应用管理。CLI 和 Full MCP 共用桌面端权限检查。Lite 提供 22 个只读工具。

| 从点击到画面变化 | 优化前的本地构建 | 1.0 优化版 | 延迟降低 |
| --- | ---: | ---: | ---: |
| 桌面 GUI | 186.5 ms | 102 ms | 45.3% |
| 常驻 Full MCP | 190.5 ms | 98.5 ms | 48.3% |
| 单次 CLI | 350.5 ms | 89.5 ms | 74.5% |

两版均在本机 iPhone 14 模拟器上测试，系统为 iOS 26.3，画面为 1170 × 2532，目标帧率 30 fps。各入口点击同一个测试按钮 11 次，去掉首次后取中位数。计时从提交手势开始，到首次解码出标签变化结束，不含屏幕合成和模型推理。数据仅代表模拟器。[原始数据](docs/tap-latency.csv)包含基线、并行测试和表中采用的空闲复测。三个入口的调用完成中位数依次为 360、361.5、363 毫秒。

**1.1.0** · 主界面跟随系统语言，可在「工具 → Language」切换中、英、日、韩、德、法、西班牙语，重启生效。部分确认框和诊断仍为中文或英文，支持本地中英文 OCR。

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

每次连接默认使用**手动操作**，可以在桌面点击、拖动和输入，MCP 和 CLI 只能读取。选择**自动测试**并确认后，Full MCP 和 CLI 可临时操作。**观看模式**禁止三个入口发送操作。离开自动测试即撤销授权，Lite 始终只读。

## 接入 Agent

**只读扩展** — 先运行桌面应用，在支持 MCPB 和 Node.js 18+ 的客户端中导入 [Releases](https://github.com/soloong/iOS-Mirror-Copilot/releases) 里的 Lite 扩展。它连接本机应用，不能发送手势。也可以执行 `python3 -B mcpb/build.py`，从 `build/` 目录导入生成的 `.mcpb` 文件。

点击「接入 MCP」复制当前应用的配置。以 Codex 为例，按实际安装位置填写绝对路径。

```toml
[mcp_servers.ios_copilot]
command = "/Applications/Mirror Copilot for iOS.app/Contents/MacOS/ios-copilot"
args = ["mcp", "--lite"]
```

Lite 提供 22 个只读工具。去掉 `--lite` 可加载全部 48 个工具。Full MCP 和 CLI 只有在桌面端确认「自动测试」后才能控制设备，授权最长 15 分钟。退出自动测试或断开连接时撤销，已经发出的操作可能执行完成。性能归档和追踪需要单独授权。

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

本机 iPhone 模拟器的短按通过 WDA 合成 XCTest 触摸事件。长按、滑动及真机操作沿用原路径。普通的 `tap X Y` 和 `swipe X Y END_X END_Y` 直接请求桌面常驻服务。带 `--window`、`--device` 等选项时仍走完整命令解析，两条路径都由同一服务校验权限。

连续操作可以使用 `mirror_sequence`，指定前台应用包名并设置 `confirm: true`。步骤间默认等待 250 毫秒。如果断言已确认下一步可以执行，可在该步骤设置 `delay_ms: 0`。点击超时后请先检查画面，避免重复操作。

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

## 视觉断言与操作验证

点击「识别 → 框选区域」，下一次拖动只选区，不会操作设备。「编辑断言」支持 OCR、控件、颜色、基准比较和模板。单步最多 8 个条件，可选全部满足、任意满足或单条取反。点击「添加」生成可编辑的 JSON，点击「验证」检查当前画面。也可在「工具 → 识别」导入 JSON，审阅后选择运行用例、连续操作或执行并验证。导入不会触发执行。

```sh
build/ios-copilot observe '{"mode":"baseline"}'
build/ios-copilot ocr --region 0 0 300 200
build/ios-copilot find-color '{"color":"#FFFFFF","region":[0,0,100,100],"tolerance":12}'
build/ios-copilot find-image '{"template":[50,80,80,30],"tolerance":12}'
build/ios-copilot compare '{"region":[0,0,300,200],"max_pixels":20}'
build/ios-copilot observe '{"mode":"stable","stable_ms":500}'
build/ios-copilot act-and-verify '{"action":{"action":"tap","x":120,"y":200},"expect":{"conditions":[{"ui":"已保存"}]}}'
```

MCP 复用参数，工具名加 mirror_ 前缀并把短横线换成下划线。区域格式是 [左,上,宽,高]，模板来自本次基准图，按原尺寸查找。断开后需重建基准。视频压缩会影响颜色，建议设置容差。响应时间从主机发出动作到接收变化帧，建议排除时钟区域。sent 为 null 表示无法确定是否送达，先检查画面，避免重复提交。

「工具 → 操作轨迹」默认关闭回看。开启后本机只读客户端可读取最近 8 秒、90 帧或 16 MiB 以内的画面，任一上限生效即淘汰旧帧。另保留最近 100 次手势。通过 timeline 查 capture_id，可查历史画面或识别文字。关闭回看会清空历史与基准。单次操作验证在执行期间临时缓存画面。

## 模拟器与性能

1. 在「工具 → 连接」启动已安装的模拟器。若没有 WDA 且 8100、9100 端口空闲，选 Simulator WDA，准备好后连接 localhost。
2. 打开一个已安装的第三方模拟器应用。开启自动测试后点「授权模拟器管理」。服务核对前台 PID、可执行文件与 Bundle ID。启动、停止应用和外链需要明确 confirm。安装和卸载还要在桌面核对具体 .app 或 Bundle ID，可立即执行或给 MCP、CLI 保留 60 秒的一次授权。
3. 录屏、应用日志与崩溃摘要需再点「性能 → 授权归档」。视频录制整个模拟器屏幕，保存在 Reports 目录。请使用测试数据。
4. 在 regression-start 加 --metrics 采集模拟器进程 CPU、常驻内存 KiB 与 WDA 往返耗时。对比结果包含各项差值，退化判定只针对验证耗时。失败时返回所在轮次、步骤、条件命中情况或错误原因。用 profile-report RUN_ID --format html -o report.html 导出。投屏帧率仅代表主机收帧。

## iPhone 模拟器回归

在装有完整 Xcode 的 Mac 上运行 `bash Tests/iphone.sh`。如果没有 iOS 运行时，可在 Xcode 设置的 Components 中安装，或运行 `xcodebuild -downloadPlatform iOS`。确保 8100 和 9100 端口空闲。可用 `DEVELOPER_DIR` 指定 Xcode 路径。

测试脚本会新建临时 iPhone，启动 WDA 和[项目自带的 UIKit 测试应用](Tests/iPhone/main.m)，验证投屏、OCR、控件树及权限隔离。应用初始显示 **Ready**，通过 Full MCP 点击后显示 **Passed**，回放录制的手势后应恢复 **Ready**。撤权后再次点击应被拒绝。

结束时只清理本轮临时设备。成功后可查看 `build/iphone.json`。[GitHub Actions](.github/workflows/iphone.yml) 在分支推送、拉取请求和手动触发时执行同一套测试。USB 传输、真机签名和硬件时延需要单独评估。

## 性能与隐私

「性能」面板可采样前台进程 PID、WDA 请求耗时和主机收帧情况。授权归档后，可为 Xcode 支持的 USB 目标请求 Time Profiler 追踪。本版尚未从追踪自动提取 CPU 或内存占比。报告目录为 `~/Library/Application Support/iOSMirrorCopilot/Reports`。

本机同一用户下的进程可以访问本地套接字并共用当前授权。请只连接可信客户端。Agent 可能把工具返回的画面、控件或文字交给所选模型服务。请勿对公网开放 WDA，测试结束后断开连接。

本版沿用 Android 版的主要工具名和通用用例结构，用「工具 → 连接 → 新建窗口」连接其他设备。用 windows 查看窗口，CLI 用 --window ID，MCP 用 window_id。每个窗口独立授权，同一设备仅可被一个窗口占用，localhost 只支持一条连接。ADB、APK 和 Perfetto 等专属工具未引入。测试命令见 [英文文档](README.md#tests)。

原创代码采用 [MIT 许可证](LICENSE)，允许个人和商业使用。[第三方说明](THIRD_PARTY.md)。

## 用例实验室（源码版）

[双端回放、Maestro 导入与 JUnit 报告](docs/case-lab.md)。
