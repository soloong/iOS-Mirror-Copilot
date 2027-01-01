## Mirror Copilot for iOS 1.0.0

Download the **macOS arm64 ZIP** for Apple silicon. Unzip and move the app to Applications. The app is ad hoc signed and not notarized. You can also [build from source](https://github.com/soloong/iOS-Mirror-Copilot#start-on-macos).

- Use the sidebar for local Vision OCR, accessibility checks, visual assertions, replay and performance reports.
- Connect a terminal or MCP client to the same desktop session. Manual mode is the default. Full MCP and CLI input require explicit, temporary Automation approval. Watch mode blocks input.
- The optional **Lite MCPB** requires Node.js 18+ and the running desktop app. Its 22 tools remain read-only.
- Short taps use native XCTest touch synthesis on local simulators. Median time to a decoded screen change on an iPhone 14 simulator was 102 ms in the GUI, 98.5 ms over persistent Full MCP and 89.5 ms with the CLI. [Method and measurements](https://github.com/soloong/iOS-Mirror-Copilot#whats-new-in-10).

[中文安装与使用说明](https://github.com/soloong/iOS-Mirror-Copilot/blob/main/README.zh-CN.md)
