import AppKit
import UniformTypeIdentifiers

extension Desktop {
  // Equal-width rows keep controls aligned as the language changes.
  func row(_ buttons: Action...) -> NSStackView {
    let group = stack(buttons, 8)
    group.distribution = .fillEqually
    for button in buttons {
      button.setContentHuggingPriority(.defaultLow, for: .horizontal)
      button.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
      button.toolTip = button.title
    }
    return group
  }

  func shortcut(_ title: String, _ key: String, _ icon: String = "") -> Action {
    let item = button(title, #selector(runShortcut), icon)
    item.identifier = NSUserInterfaceItemIdentifier(key)
    shortcuts[key] = item
    return item
  }

  @objc func runShortcut(_ sender: Action) {
    guard let key = sender.identifier?.rawValue else { return }
    performTool(key, title: sender.title)
  }

  func heading(_ title: String, _ note: NSTextField? = nil) -> NSStackView {
    let section = stack([label(title, 13, .semibold), spacer()])
    if let note {
      note.lineBreakMode = .byTruncatingTail
      note.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
      section.addArrangedSubview(note)
    }
    return section
  }

  private func disclosure(_ title: String, _ note: NSTextField, _ rows: NSStackView) -> NSView {
    let button = NSButton(title: tr(title), target: self, action: #selector(fold))
    button.isBordered = false
    button.font = .systemFont(ofSize: 13, weight: .semibold)
    button.contentTintColor = .ink
    button.imagePosition = .imageLeading
    button.identifier = NSUserInterfaceItemIdentifier(rows === visualRows ? "visual" : "history")
    rows.spacing = 9
    rows.isHidden = rows === historyRows
    button.image = NSImage(
      systemSymbolName: rows.isHidden ? "chevron.right" : "chevron.down",
      accessibilityDescription: nil)
    folds.append(button)
    let bar = stack([button, spacer(), note])
    bar.heightAnchor.constraint(equalToConstant: 20).isActive = true
    return bar
  }

  @objc private func fold(_ sender: NSButton) {
    let rows = sender.identifier?.rawValue == "visual" ? visualRows : historyRows
    rows.isHidden.toggle()
    if rows === visualRows && rows.isHidden {
      selecting = false
      updatePanel()
    }
    refreshArrows()
  }

  func buildPanels() {
    let assertion = button("编辑断言", #selector(assertionEditor), "checkmark.rectangle")
    assertion.primary = true
    group(
      visualRows,
      [
        row(
          shortcut("框选区域", "select", "viewfinder"), shortcut("清除选区", "clear"),
          shortcut("区域 OCR", "ocr")),
        row(
          shortcut("查找颜色", "find_color", "eyedropper"), shortcut("建立基准", "baseline"),
          shortcut("对比基准", "compare")),
        row(
          shortcut("匹配模板", "find_image"), shortcut("等待变化", "response"), shortcut("等待稳定", "stable")),
      ])
    group(
      historyRows,
      [
        row(
          shortcut("开启画面回看", "history", "clock.arrow.circlepath"),
          shortcut("操作轨迹", "timeline", "point.topleft.down.to.point.bottomright.curvepath")),
        row(shortcut("历史画面", "capture", "photo"), shortcut("历史帧 OCR", "past", "text.viewfinder")),
      ])
    group(
      inspect,
      [
        row(
          button("识别文字", #selector(ocr), "text.viewfinder"),
          button("控件树", #selector(tree), "list.bullet.indent"),
          button("保存截图", #selector(saveFrame), "camera")),
        row(assertion, shortcut("导入 JSON", "import", "square.and.arrow.down")),
        line(), disclosure("视觉分析", areaNote, visualRows), visualRows,
        line(), disclosure("变化回看与轨迹", historyNote, historyRows), historyRows,
      ])
    let send = shortcut("发送", "send", "arrow.up.circle")
    send.primary = true
    field.target = self
    field.action = #selector(sendText)
    group(
      replay,
      [
        stack([field, send]),
        line(), heading("操作录制", automationNote),
        row(
          shortcut("录制", "record", "record.circle"), shortcut("生成用例", "finish"),
          shortcut("回放一次", "play", "play.fill")),
        stack([semantic]), stack([matrix,evidence]), row(shortcut("授权一次矩阵", "approve_matrix")),
        line(), heading("用例验证"),
        row(
          shortcut("导入 JSON", "load", "square.and.arrow.down"),
          button("编辑断言", #selector(assertionEditor), "checkmark.rectangle")),
        row(
          shortcut("运行用例", "run_case"), shortcut("执行并验证", "act_and_verify"),
          shortcut("连续操作", "sequence")),
      ])
    group(
      performance,
      [
        heading("网速 · 代理限速"),
        row(shortcut("授权并启动", "speed_start"),shortcut("调整", "speed_set"),shortcut("状态", "speed_status")),
        row(shortcut("解除限速", "speed_release"),shortcut("停止代理", "speed_stop")),
        line(), heading("性能", profileNote),
        row(
          shortcut("进程采样", "runtime"), shortcut("采样 15 秒", "profile"), shortcut("追踪 5 秒", "trace")),
        row(shortcut("Case Lab · JSON", "case_lab"), shortcut("Maestro", "maestro")),
        row(shortcut("JUnit XML", "junit"), shortcut("HAR", "har")),
        row(shortcut("性能对比", "regression_compare"), shortcut("HTML 报告", "html", "doc.richtext")),
        line(), heading("应用日志"),
        row(
          shortcut("应用日志", "read_log", "list.bullet"),
          shortcut("崩溃摘要", "crash_reports", "exclamationmark.triangle")),
        row(shortcut("授权归档", "archive", "lock.open")),
      ])
    group(
      apps,
      [
        heading("模拟器", simNote),
        row(
          shortcut("模拟器", "simulators"), shortcut("启动模拟器", "boot"),
          shortcut("Simulator WDA", "runner")),
        row(shortcut("授权模拟器管理", "bind", "lock.open")),
        line(), heading("应用管理"),
        row(shortcut("启动应用", "start_app", "play"), shortcut("停止应用", "stop_app", "stop")),
        row(
          shortcut("安装应用", "install_app"), shortcut("卸载应用", "uninstall_app"),
          shortcut("打开外链", "launch_link", "link")),
        row(shortcut("模拟定位", "simulate_location"), shortcut("模拟通知", "simulate_notification")),
        line(), heading("屏幕录制", videoNote),
        row(
          shortcut("录屏 15 秒", "video_start", "video"), shortcut("停止录屏", "video_stop"),
          shortcut("授权归档", "videoArchive")),
      ])
    for panel in [inspect, replay, performance, apps] { panel.spacing = 8 }
  }

  func refreshArrows() {
    for (button, rows) in zip(folds, [visualRows, historyRows]) {
      button.image = NSImage(
        systemSymbolName: rows.isHidden ? "chevron.right" : "chevron.down",
        accessibilityDescription: nil)
    }
  }

  func updatePanel() {
    refreshArrows()
    areaNote.stringValue =
      selecting ? tr("拖动选择 · Esc 取消") : region.map { "\($0[2]) × \($0[3]) px" } ?? tr("整屏")
    historyNote.stringValue = tr(history ? "已开启" : "未开启")
    automationNote.stringValue = tr(recording ? "录制中" : enabled ? "自动测试" : "需自动测试")
    profileNote.stringValue = tr(!enabled ? "需自动测试" : archived ? "已授权归档" : "未授权归档")
    simNote.stringValue = tr(!enabled ? "需自动测试" : bound ? "已授权" : "未授权")
    videoNote.stringValue = tr(video ? "录制中" : !bound ? "需模拟器授权" : archived ? "已授权归档" : "未授权归档")
    shortcuts["history"]?.title = tr(history ? "停止回看并清空" : "开启画面回看")
    shortcuts["select"]?.title = tr(selecting ? "取消" : "框选区域")
    for key in ["history", "select"] { shortcuts[key]?.toolTip = shortcuts[key]?.title }
    shortcuts["select"]?.primary = selecting
    shortcuts["history"]?.primary = history
    for key in ["timeline", "capture", "past"] { shortcuts[key]?.isEnabled = history }
    for key in ["clear", "ocr", "find_image"] {
      shortcuts[key]?.isEnabled = region != nil || (key == "clear" && selecting)
    }
    shortcuts["send"]?.isEnabled = connected && (manual || enabled)
    shortcuts["record"]?.isEnabled = enabled && !recording
    shortcuts["finish"]?.isEnabled = enabled && recording
    for key in ["sequence", "act_and_verify", "play", "profile", "runtime"] {
      shortcuts[key]?.isEnabled = enabled
    }
    for key in ["install_app", "uninstall_app", "start_app", "stop_app", "launch_link"] {
      shortcuts[key]?.isEnabled = enabled && bound
    }
    for key in ["read_log", "crash_reports"] {
      shortcuts[key]?.isEnabled = enabled && bound && archived
    }
    shortcuts["trace"]?.isEnabled = enabled && archived && !local
    shortcuts["video_start"]?.isEnabled = enabled && bound && archived && !video
    shortcuts["video_stop"]?.isEnabled = video
    shortcuts["runner"]?.isEnabled = !connected
    shortcuts["bind"]?.isEnabled = enabled && local && !bound
    for key in ["archive", "videoArchive"] { shortcuts[key]?.isEnabled = enabled && !archived }
    for key in ["stop", "html", "report"] { shortcuts[key]?.isEnabled = enabled && !id.isEmpty }
  }

  @objc func saveFrame() {
    guard let image = preview.image, let bitmap = image.representations.first as? NSBitmapImageRep,
      let png = bitmap.representation(using: .png, properties: [:])
    else { return }
    let panel = NSSavePanel()
    panel.allowedContentTypes = [.png]
    panel.nameFieldStringValue = "Mirror-\(last).png"
    guard panel.runModal() == .OK, let url = panel.url else { return }
    do { try png.write(to: url, options: .atomic) } catch { NSApp.presentError(error) }
  }
}
