# Mirror Copilot for iOS

[Windows and Linux viewer](portable/README.md) · Connect to an existing WDA for live viewing, screenshots, taps and swipes. The simulator runs on a Mac.

[Windows x64 viewer](https://github.com/soloong/iOS-Mirror-Copilot/releases/download/v1.1.0/Mirror-Copilot-for-iOS-windows-x64.zip) · [Linux x64 viewer](https://github.com/soloong/iOS-Mirror-Copilot/releases/download/v1.1.0/Mirror-Copilot-for-iOS-linux-x64.zip)

Double-click to watch an existing WebDriverAgent session. Enable manual control for taps and swipes. OCR, CLI, MCP and network shaping require the Mac app.

[![M8ven Score](https://m8ven.ai/badge/mcp/soloong-ios-mirror-copilot-wkjscv?v=6b376848a7713ee2f434784fc20f93d9c2a34d48020e992e8f2832ee)](https://m8ven.ai/mcp/soloong-ios-mirror-copilot-wkjscv?s=readme) · [Lite MCP JSON](mcpb/catalog.json) · [Full MCP JSON](docs/tools.json)

[![iPhone regression](https://github.com/soloong/iOS-Mirror-Copilot/actions/workflows/iphone.yml/badge.svg?branch=main)](https://github.com/soloong/iOS-Mirror-Copilot/actions/workflows/iphone.yml)

English · [简体中文](README.zh-CN.md) · [Android companion](https://github.com/soloong/Android-Mirror-Copilot) · [Glama](https://glama.ai/mcp/servers/soloong/iOS-Mirror-Copilot) · [MCP Registry](https://registry.modelcontextprotocol.io/?q=ios-mirror-copilot)

**Did the tap actually work?** Mirror an iPhone, iPad or simulator on your Mac. Reproduce a bug by hand and let an agent verify the result with OCR and the UI tree. Enable Automation for scripted input.

[Connect a device](#connect-a-device) · [Set up MCP](#connect-an-ai-agent) · [Run the simulator test](#iphone-simulator) · [CLI examples](#cli)

[Download for Apple silicon](https://github.com/soloong/iOS-Mirror-Copilot/releases/download/v1.1.0/iOS-Mirror-Copilot-1.1.0-macOS-arm64.zip) · [Read-only Lite MCPB](https://github.com/soloong/iOS-Mirror-Copilot/releases/download/v1.1.0/ios-mirror-copilot-1.1.0.mcpb) · [Release notes](https://github.com/soloong/iOS-Mirror-Copilot/releases/tag/v1.1.0)

Unzip the desktop app and move it to Applications. The build is ad hoc signed and not notarized. If macOS blocks it, build from source below. Lite requires the desktop app and Node.js 18+.

**Why did the first tap fail after a swipe?** The agent checks both sample apps with OCR, isolates a label used as state and verifies the boolean fix. Across eight warm pairs, running Android and iOS in parallel cut median regression time by **24.1%** (3.89 s → 2.95 s).

[▶ English · 60 s](https://cdn.jsdelivr.net/gh/soloong/iOS-Mirror-Copilot@e006c82/docs/first-tap/EN.mp4) · [▶ 中文 · 60 秒](https://cdn.jsdelivr.net/gh/soloong/iOS-Mirror-Copilot@e006c82/docs/first-tap/ZH.mp4) · [Case, patch and timings](docs/regression-demo.md)

[![Swipe up, then tap once. The sample returned Ready instead of Passed. Watch both platforms before and after the fix.](docs/replay-en.gif)](https://cdn.jsdelivr.net/gh/soloong/iOS-Mirror-Copilot@e006c82/docs/first-tap/EN.mp4)

**[Generate a Lite config](docs/lite_setup.py)** · From the repository root, run `python3 docs/lite_setup.py codex`. Use `json` or `vscode` for other clients. Merge the printed entry into your settings and reload. The script checks the tool list without changing files or touching a device.

![Mirror Copilot for iOS mirroring Maps on the iPhone 14 simulator, with the Inspect sidebar open](docs/maps-desktop.jpg)

The iPhone 14 simulator is running Maps. The desktop sidebar provides region selection, OCR, UI inspection and visual comparisons alongside the live screen.

### What's new in 1.0

The sidebar brings OCR, visual assertions, replay, performance and app controls next to the live screen. The CLI and Full MCP share the desktop permission checks. Lite offers 22 read-only tools.

| Tap to decoded screen change | Previous local build | 1.0 optimized | Reduction |
| --- | ---: | ---: | ---: |
| Desktop GUI | 186.5 ms | 102 ms | 45.3% |
| Persistent Full MCP | 190.5 ms | 98.5 ms | 48.3% |
| One-shot CLI | 350.5 ms | 89.5 ms | 74.5% |

Local iPhone 14 simulator, iOS 26.3, 1170 × 2532, 30 fps target. Each entry toggled the same fixture label 11 times. Medians exclude the first tap. Timing starts at gesture submission and ends at the first decoded label change, before display compositing. This compares two local builds on the simulator. It excludes model reasoning and does not measure physical devices. [Raw samples](docs/tap-latency.csv) include the baseline, a run with concurrent tests and the idle retest shown here. WDA completion medians were 360, 361.5 and 363 ms respectively.

**1.1.0** · Use Tools → Language to switch the main controls between Chinese, English, Japanese, Korean, German, French and Spanish after restart. Some diagnostics and confirmation messages remain in Chinese or English. Local Vision OCR supports English and Simplified Chinese.

| What you need | How to do it |
| --- | --- |
| Read the screen | Use the 22-tool Lite profile for screenshots, OCR and accessibility checks |
| Operate a test app | Enable Automation on the desktop to allow taps, swipes and text input through Full |
| Repeat a bug | Capture desktop gestures, review the JSON plan and add expected results before replay |
| Investigate delays | Compare verification times and inspect WDA requests, frame arrivals and local reports |

![Read the screen, authorize a tap, verify the new label and replay](docs/agent-replay.gif)

**Illustrated simulator run** · [View the GitHub Actions results](https://github.com/soloong/iOS-Mirror-Copilot/actions/runs/52884902814). On the iPhone 14 simulator, Lite refused input. With desktop approval, Full changed Ready to Passed. One replay restored Ready. Timings come from this single run.

![Desktop preview of the connection guide](docs/desktop.png)

## Start on macOS

Build on macOS 15 with Swift 6 command line tools. The build downloads digest-pinned Python and WebDriverAgent archives. You do not need to install Appium, Node.js, a separate Python runtime or iproxy to use the built app.

```sh
git clone https://github.com/soloong/iOS-Mirror-Copilot.git
cd iOS-Mirror-Copilot
bash build.sh
open "build/Mirror Copilot for iOS.app"
```

The local build is ad hoc signed for the Mac that builds it. You can copy the app into Applications. Use **打开图片** to recognize a PNG or JPEG without an iPhone. File OCR stays in the desktop window.

### Connect a device

1. **Existing WDA** — Choose the USB device or the existing loopback endpoint on ports 8100 and 9100. Click **连接设备**. Use a dedicated WDA server. Watch mode does not create an XCTest session.
2. **First deployment** — Install and open [Xcode](https://apps.apple.com/app/xcode/id497799835), add your Apple account, connect and unlock the USB device, trust the Mac and enable Developer Mode on iOS 16+. See [Appium device preparation](https://appium.github.io/appium-xcuitest-driver/10.43/getting-started/device-setup/).
3. Click **刷新环境** and choose the development team if prompted. Confirm **准备 WDA** to build, sign, install and start the runner. This lets Xcode register the device with Apple and manage provisioning. The project is prepared locally with a team-specific bundle ID. No global Xcode selection is changed. Once ready, click **连接设备**.
4. If setup fails, inspect `~/Library/Application Support/iOSMirrorCopilot/setup.log` locally. Remove device or account details before sharing logs. Existing USB WDA needs ports 8100 and 9100 on the device. The desktop falls back to individual frames when MJPEG is unavailable.

Every connection starts in **Manual (手动操作)**. You can tap, drag or type from the desktop while MCP and CLI stay read-only. **Automation (自动测试)** temporarily allows Full MCP and CLI input after confirmation. **Watch (观看模式)** blocks input from all three interfaces. Switching out of Automation revokes the grant. Lite stays read-only in every mode.

## Connect an AI agent

**Read-only extension** — With the desktop app running, import the Lite `.mcpb` from [Releases](https://github.com/soloong/iOS-Mirror-Copilot/releases) into a compatible client with Node.js 18+. This package connects to the local app and cannot send gestures. For a source build, run `python3 -B mcpb/build.py` and import the file from `build/`.

Click **接入 MCP** and copy the generated JSON into a compatible client. For Codex or another TOML client, use the absolute executable path for your installation.

```toml
[mcp_servers.ios_copilot]
command = "/Applications/Mirror Copilot for iOS.app/Contents/MacOS/ios-copilot"
args = ["mcp", "--lite"]
```

Keep `--lite` for 22 read-only tools. Remove it to expose the full 48-tool catalog. Opening Full does not grant control. Only **自动测试** on the desktop grants input for up to 15 minutes. Selecting Manual or Watch revokes the grant. Archiving and Time Profiler require a second approval. A command already delivered to WDA may finish.

Example prompt for an agent with Lite access

> Check mirror_capabilities. Use mirror_ocr to find the current page title and mirror_ui_state to check for a visible Done button. Report both observations without sending input.

Example for an approved Full session

> Confirm the target bundle and screen. Record two manual gestures using mirror_case_record_start and mirror_case_record_stop. Show me the plan. Wait for approval before replaying it once with an explicit expected result.

## CLI

Run commands from the checkout with the desktop running. The installed app also contains the same executable at Contents/MacOS/ios-copilot.

```sh
build/ios-copilot tools
build/ios-copilot status
build/ios-copilot ocr
build/ios-copilot find Settings
build/ios-copilot screenshot -o screen.png
build/ios-copilot call mirror_wait_visual '{"conditions":[{"ui":"Done"}],"timeout_ms":3000}'
```

On a local iPhone simulator, a short tap uses WDA's native XCTest touch synthesis. Long presses, swipes and physical devices use the classic WDA routes. Plain `tap X Y` and `swipe X Y END_X END_Y` commands send their arguments straight to the running desktop service. Options such as `--window` and `--device` keep the full CLI parser. Both routes enforce the same permissions.

For a series of steps, use `mirror_sequence` with the expected foreground package and `confirm: true`. The default gap between steps is 250 ms. Set `delay_ms: 0` on a step when its assertion already establishes readiness. If a tap times out, inspect the current frame before deciding whether to send it again.

Input examples for a test app with Automation enabled

```sh
build/ios-copilot tap 120 200
build/ios-copilot swipe 200 600 200 250
build/ios-copilot send-text 'Test message'
```

Coordinates refer to the complete incoming frame with the origin at the top left. A JPEG preview can be smaller. Use the width and height returned by OCR or a full screenshot. The driver converts frame pixels to XCTest points before input. Open Tools → Setup → New window to connect another device. Use `windows` and `--window ID` or MCP `window_id`. Each window owns its authorization and exclusively locks its selected serial. One localhost WDA endpoint is supported.

### Record, verify and compare

Replace the example bundle ID with your foreground app. Perform gestures through the desktop preview between the two capture commands. Physical touches and typed text are excluded.

```sh
build/ios-copilot case-record-start com.example.demo
build/ios-copilot case-record-stop -o plan.json
```

Review the plan. Add an expectation to a recorded step where appropriate, for example `"expect":{"conditions":[{"ocr":"Saved"}],"timeout_ms":3000}`. OCR recognizes English and Simplified Chinese locally. A plan without assertions is unverified. Restore the starting state before each run.

```sh
build/ios-copilot regression-start plan.json --rounds 2 --confirm
build/ios-copilot profile-status RUN_ID
build/ios-copilot profile-report RUN_ID -o first.json
build/ios-copilot regression-compare first.json second.json
```

Use the actual run ID. Export the latest report before starting another run. Each plan is limited to 100 steps, 1,000 rounds and ten minutes. An assertion failure or a foreground mismatch stops replay. Comparison requires the same plan, device identifier and round count. It flags an increase in median post-command verification time larger than both 100 ms and 20 percent. This metric includes frame delivery, recognition and foreground checks. It does not measure raw hardware latency. Keep your own build labels and use one device per localhost endpoint.

### Diagnostics

`runtime BUNDLE_ID` reports the foreground PID, WDA round-trip and host stream health. `profile-start BUNDLE_ID --seconds 15` samples them. With archival approval, `--archive --trace-seconds 5` requests a local Xcode Time Profiler recording on a supported USB process. Reports are under `~/Library/Application Support/iOSMirrorCopilot/Reports`. This preview does not derive app CPU or memory percentages from the trace.

## Vision, gestures and simulator diagnostics

**Inspect → Select region** consumes the next drag without sending it to the device. In **Edit assertions**, add up to eight conditions using OCR, accessibility, color, reference comparison or a template. Choose AND, OR or negate individual checks. Add generates editable case JSON. Verify checks the current screen. Importing a file never executes it. Use Tools → Inspect to run the reviewed case, sequence or single action JSON. The template is a rectangle from the current in-memory baseline at native scale. Recreate the baseline after disconnecting.

```sh
build/ios-copilot observe '{"mode":"baseline"}'
build/ios-copilot ocr --region 0 0 300 200
build/ios-copilot find-color '{"color":"#FFFFFF","region":[0,0,100,100],"tolerance":12}'
build/ios-copilot find-image '{"template":[50,80,80,30],"tolerance":12}'
build/ios-copilot compare '{"region":[0,0,300,200],"max_pixels":20}'
build/ios-copilot observe '{"mode":"stable","stable_ms":500}'
build/ios-copilot act-and-verify '{"action":{"action":"tap","x":120,"y":200},"expect":{"conditions":[{"ui":"Saved"}]}}'
```

MCP uses the same argument objects and the `mirror_` prefix with underscores. `sent: null` means delivery is uncertain. Inspect first. Never retry automatically. Response time runs from host dispatch to the first matching received frame. Use a region to exclude the clock and other animations. Pixel accuracy is limited by WDA compression. History is off by default. Enabling Timeline shares up to 8 seconds, 90 compressed frames or 16 MiB (first limit reached) and 100 recent gestures with local readers. Use `timeline` then `timeline '{"capture_id":42,"ocr":true}'`. Disabling clears the history and baseline. A separate temporary buffer supports in-flight checks.

**Simulator** — Boot an installed simulator in Tools → Setup. Choose Simulator WDA when ports 8100 and 9100 are free, then connect localhost. Open a user-installed app and approve simulator management under Automation. Binding checks the foreground PID, executable and bundle. Only the desktop can grant access. To install or remove an app, review the specific simulator .app or bundle ID on desktop. Run immediately or reserve one matching request for 60 seconds. CLI and MCP require `confirm:true`. Recording, logs and crash summaries require separate archive approval. Simulator recordings use simctl and may include the whole simulator screen. They remain in the Reports folder. No device resets are performed.

**Regression** — Add `--metrics` to regression-start for host CPU percentage, resident memory in KiB and WDA round-trip medians when available. Compare like-for-like runs on the same simulator. Reports include deltas and failure context. The verdict threshold applies only to verification time. Stream FPS measures incoming frames. `profile-report RUN_ID --format html -o report.html` exports a standalone report. The viewer can inspect these results with an agent without automatically sending logs to a model.

## Privacy and scope

The CLI and MCP use a per-user Unix socket. Other processes running as the same macOS user can access this socket and share current permissions. Only connect trusted clients. Requests from AI clients may forward returned screen contents or text to their configured provider. Use trusted devices, accounts and dedicated test data. Do not use a network-exposed WDA. Disconnect when finished.

This project shares Android's command naming and common gesture and assertion shapes. Android-only ADB, APK, shell and Perfetto tools are intentionally absent. Run `tools` to see supported parameters. Legacy `ocr FILE` and `capture` work directly on a local file and the loopback WDA respectively.

## iPhone Simulator

Run `bash Tests/iphone.sh` on a Mac with full Xcode and an installed iOS simulator runtime. If needed, install the runtime in Xcode Settings → Components or run `xcodebuild -downloadPlatform iOS`. Set `DEVELOPER_DIR` for a nonstandard Xcode location. Keep ports 8100 and 9100 free.

The script creates a disposable iPhone and builds a small UIKit app from [source](Tests/iPhone/main.m). It runs WebDriverAgent in the simulator, checks the live MJPEG stream and OCR, verifies that restricted inputs are refused and runs the following test.

| Step | Expected result |
| --- | --- |
| Read accessibility elements | The test app shows **Ready** |
| Capture a Full MCP tap on the center button | **Passed** appears |
| Replay the reviewed gesture with a UI assertion | The label returns to **Ready** |
| Revoke Automation | The CLI refuses further taps |

The script removes only its temporary iPhone. Inspect `build/iphone.json` after a successful run. The [Actions workflow](.github/workflows/iphone.yml) uses this same script for pushes to branches, pull requests and manual runs. Simulator checks cover software behavior. USB transport, physical device signing and hardware timing are separate.

## Tests

After building, free local ports 8100 and 9100 and run the following. The integration test uses an isolated home and simulated HTTP/MJPEG endpoints.

```sh
python3 Tests/smoke.py
python3 Tests/integration.py
"build/Mirror Copilot for iOS.app/Contents/Resources/python/bin/python3" -B Tests/prepare.py
```

Original code is available under [MIT](LICENSE). See [third-party notices](THIRD_PARTY.md).

## Case Lab (source build)

[Replay one flow on both platforms, convert Maestro steps and export JUnit reports](docs/case-lab.md).
