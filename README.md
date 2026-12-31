# Mirror Copilot for iOS

[![iPhone regression](https://github.com/soloong/iOS-Mirror-Copilot/actions/workflows/iphone.yml/badge.svg?branch=main)](https://github.com/soloong/iOS-Mirror-Copilot/actions/workflows/iphone.yml)

English · [简体中文](README.zh-CN.md) · [Android companion](https://github.com/soloong/Android-Mirror-Copilot) · [Glama](https://glama.ai/mcp/servers/soloong/iOS-Mirror-Copilot) · [MCP Registry](https://registry.modelcontextprotocol.io/?q=ios-mirror-copilot)

**Test iPhone and iPad apps from a Mac, a terminal or an AI agent.** Mirror Copilot gives MCP clients and the desktop app a shared view of the same device. Ask an agent to read a screen, locate a button and check what changed after a tap.

[Connect a device](#connect-a-device) · [Set up MCP](#connect-an-ai-agent) · [Run the simulator test](#iphone-simulator) · [CLI examples](#cli)

**0.2.0 developer preview** · Native macOS interface in Simplified Chinese. Local Vision OCR supports English and Simplified Chinese.

| What you need | How to do it |
| --- | --- |
| Read the screen | Use the 15-tool Lite profile for screenshots, OCR and accessibility checks |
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

## Connect an AI agent

**Read-only extension** — With the desktop app running, import the Lite `.mcpb` from [Releases](https://github.com/soloong/iOS-Mirror-Copilot/releases) into a compatible client with Node.js 18+. This package connects to the local app and cannot send gestures. For a source build, run `python3 -B mcpb/build.py` and import the file from `build/`.

Click **接入 MCP** and copy the generated JSON into a compatible client. For Codex or another TOML client, use the absolute executable path for your installation.

```toml
[mcp_servers.ios_copilot]
command = "/Applications/Mirror Copilot for iOS.app/Contents/MacOS/ios-copilot"
args = ["mcp", "--lite"]
```

Keep `--lite` for 15 read-only tools. Remove it to expose the full 27-tool catalog. Opening Full does not grant control. Only **开启自动测试** on the desktop grants input for up to 15 minutes. **切回观看模式** revokes the grant. Archiving and Time Profiler require a second approval. A command already delivered to WDA may finish.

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

Input examples for a test app with Automation enabled

```sh
build/ios-copilot tap 120 200
build/ios-copilot swipe 200 600 200 250
build/ios-copilot send-text 'Test message'
```

Coordinates refer to the complete incoming frame with the origin at the top left. A JPEG preview can be smaller. Use the width and height returned by OCR or a full screenshot. The driver converts frame pixels to XCTest points before input. Only the main window is supported.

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
