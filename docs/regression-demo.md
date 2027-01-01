# A tap was sent. Did the test pass?

[▶ English · 60 s](https://cdn.jsdelivr.net/gh/soloong/iOS-Mirror-Copilot@e006c82/docs/first-tap/EN.mp4) · [▶ 中文 · 60 秒](https://cdn.jsdelivr.net/gh/soloong/iOS-Mirror-Copilot@e006c82/docs/first-tap/ZH.mp4) · [Java + Objective-C patch](first-tap/fix.diff) · [Raw timings](first-tap/data/benchmark.json)

[English MP4 on GitHub](first-tap/EN.mp4) · [中文 MP4 源文件](first-tap/ZH.mp4)

## One swipe, one tap, no retries

The agent reproduced a known bug on an Android 12 emulator and an iPhone 14 simulator. A tap without a swipe passed on both. After a swipe, OCR read `Ready` where the test expected `Passed`. A second tap could have hidden the failure. The agent stopped, compared the two handlers and moved state out of the label. After rebuilding, both apps passed on the first tap and reset on the next.

The video uses edited screen recordings and overlays the actual code changes. Android used ADB for gestures and read-only Lite MCP for observation. iOS used Full MCP with Automation enabled for both gestures. Each platform checked four states with `mirror_ocr`. [Compare the recorded steps](first-tap/data/).

| Warm regression | Median across 8 pairs |
| --- | ---: |
| Android then iOS | 3,892.5 ms |
| Android and iOS together | 2,953.5 ms |

We alternated which mode ran first. All 128 benchmark checks passed. Parallel execution cut median elapsed time by **24.1%**. Timing starts with both apps ready and ends when both reset checks pass. It excludes diagnosis, editing, builds, installation, startup and the pauses in the video. Run `python3 docs/first-tap/verify.py` from a checkout to check the saved results offline.

## 首次点击失败后，先别重试

这是两个原生示例中的已知缺陷。直接点击，两端都通过。先上滑再点击，OCR 却读到 Ready。重试会掩盖这次失败。Agent 对照两端处理器，发现上滑改写了用于判断状态的文案。改用独立布尔值并重新编译后，两端首次点击通过，第二次点击复位。

视频由模拟器录屏剪辑而成，叠加了代码改动。Android 通过 ADB 操作、只读 Lite MCP 观察，iOS 通过已授权的 Full MCP 上滑和点击。两端均使用 OCR 验证。预热后交替安排串行和并行的先后顺序，8 组共 128 次检查全部通过。24.1% 仅表示双端并行回归的耗时降幅，不含诊断、改码、构建、安装、启动或剪辑停顿。

## Earlier GIF capture / 原动图的录制方式

This replay uses actual mirrored frames from two separate runs, paced for reading. The bug lives in the sample UI. Android recreates the original UIKit fixture logic. No production app, account or live customer data was used.

| Step | Original | Fixed |
| --- | --- | --- |
| Open the sample | Ready | Ready |
| Swipe up below the button | Swiped up | Swiped up |
| Tap Run test once | Ready | Passed |
| Tap again after the fix | — | Ready |

The swipe handler writes a message to the label. The original button used that label to decide whether to run or reset. Keep the test state in a boolean and let the label display the result. An acknowledgement that input was sent cannot establish the resulting state.

- **Android 12 emulator** · ADB sent the gestures. Lite MCP read OCR and screenshots from the desktop stream in Manual mode.
- **iPhone 14 simulator, iOS 26.3** · The CLI swiped, Full MCP tapped in Automation mode, and OCR and the UI tree confirmed the result. Lite rejected input.
- **Agent task** · “Read the current label. I will swipe and tap once. After I say done, check for Passed. Report the observed text and stop if it differs. Do not retry or send input.”

## 在两端复现

动画使用两次独立测试的投屏帧，按阅读速度回放。问题在示例应用内。滑动覆盖了标签，按钮又靠这个标签判断是运行还是复位。改用布尔值保存状态后，首次点击显示 Passed，再点一次恢复 Ready。

Android 端用 ADB 发手势，Lite MCP 只读取投屏帧。iOS 端由 CLI 上滑，自动测试模式下的 Full MCP 点击，OCR 和控件树分别核验结果。

可以先让助手只观察。「请读取当前状态。我会滑动并点击一次。等我说完成后，核对是否显示 Passed，列出实际文字。不要发送操作或重试。」

## iOS lab

The [UIKit fixture](../Tests/iPhone/main.m) stores the test state separately. The [regression](../Tests/phone.py) checks the first tap after the swipe and the subsequent reset.

With full Xcode and an iOS simulator runtime, leave local ports 8100 and 9100 free and run `bash Tests/iphone.sh` from the checkout. This builds the app and WebDriverAgent, creates a disposable simulator, runs the regression and removes that simulator. The script uses a test bridge and leaves your desktop settings alone.

[Android reproduction](https://github.com/soloong/Android-Mirror-Copilot/blob/main/docs/regression-demo.md)
