# Mirror Copilot for iOS · WDA viewer

Extract the complete x64 ZIP. Double-click **Mirror Copilot.cmd** on Windows or **Mirror Copilot.desktop** on Linux. Some desktops require **Allow Launching**. Alternatively, use Start.cmd or sh Start.sh. Install Chrome, Edge or Chromium. The packages include Python.

Start WebDriverAgent on the Mac hosting the simulator or on your authorized device. Prefer port forwarding to 127.0.0.1. Use the forwarded HTTP and MJPEG ports (defaults 8100 and 9100). If you enter a private IPv4 address, use a trusted LAN only. WDA HTTP traffic including screenshots and gestures is unencrypted. Never expose WDA to the internet.

Choose **Connect** to watch, **Enable manual control** for clicks and swipes, and **Disconnect** when finished. Only an idle WDA can accept manual control. The viewer falls back to screenshots if MJPEG is unavailable. Screenshots are saved only when requested. Keep the two ports paired to the same device.

The simulator still runs on macOS. The Mac application retains its native GUI, OCR, MCP, CLI, recording and proxy features. The portable viewer provides viewing, screenshots and manual input only.

From the source checkout run `python3 portable/desktop.py` with Python 3.10+. To package on macOS use `python3 portable/build.py windows-x64` or `python3 portable/build.py linux-x64`.

## 中文

完整解压后，Windows 双击 Mirror Copilot.cmd，Linux 打开 Mirror Copilot.desktop，按桌面环境提示允许启动。保留 Start.cmd 和 sh Start.sh。需要 Chrome、Edge 或 Chromium。

在 Mac 或授权的设备上先启动 WDA。建议转发端口到 127.0.0.1，默认控制端口 8100，视频端口 9100，两个端口必须指向同一设备。WDA 使用未加密 HTTP，只在可信网络内使用，不要暴露到公网。连接后默认观看，开启手动控制后可以点击、滑动。已有 WDA 会话不会被接管。支持保存当前截图。模拟器仍在 Mac 上运行。OCR、MCP、CLI、录屏与网速代理使用 Mac 原生版。
