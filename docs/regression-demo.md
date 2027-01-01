# A tap was sent. Did the test pass?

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
