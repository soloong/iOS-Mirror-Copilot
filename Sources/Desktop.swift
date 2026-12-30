import AppKit

@MainActor final class Desktop: NSObject, NSApplicationDelegate {
  let window = NSWindow(
    contentRect: NSRect(x: 0, y: 0, width: 1150, height: 740),
    styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
  let bridge = Bridge()
  let preview = Preview()
  let stage = Stage()
  let output = NSTextView()
  let device = NSPopUpButton()
  let team = NSComboBox()
  let info = label("正在检查环境", 12, .regular, .muted)
  let bundle = NSTextField()
  let field = NSTextField()
  let toggle = Action("开启自动测试", icon: "play.circle")
  let connectButton = Action("连接设备", icon: "cable.connector", primary: true)
  let tabs = NSSegmentedControl(
    labels: ["连接", "识别", "自动化", "性能"], trackingMode: .selectOne, target: nil, action: nil)
  let setup = NSStackView()
  let inspect = NSStackView()
  let replay = NSStackView()
  let performance = NSStackView()
  let console = NSStackView()
  let environment = label("检查中", 12, .medium, .accent)
  let prepareButton = Action("准备 WDA", icon: "wrench.and.screwdriver")
  var last = 0
  var enabled = false
  var hasXcode = false
  var polling = false
  var id = ""
  var connected = false
  var timer: Timer?

  func button(_ text: String, _ selector: Selector, _ icon: String = "") -> Action {
    let b = Action(text, icon: icon)
    b.target = self
    b.action = selector
    return b
  }

  func group(_ container: NSStackView, _ views: [NSView]) {
    container.orientation = .vertical
    container.alignment = .leading
    container.spacing = 14
    for view in views {
      container.addArrangedSubview(view)
      view.widthAnchor.constraint(equalTo: container.widthAnchor).isActive = true
    }
  }

  func step(_ icon: String, _ title: String, _ detail: String) -> NSView {
    let badge = NSView()
    badge.wantsLayer = true
    badge.layer?.cornerRadius = 11
    badge.layer?.backgroundColor = NSColor(rgb: 0xEEF0FF).cgColor
    let glyph = symbol(icon, 17, .accent)
    badge.addSubview(glyph)
    glyph.translatesAutoresizingMaskIntoConstraints = false
    NSLayoutConstraint.activate([
      badge.widthAnchor.constraint(equalToConstant: 38),
      badge.heightAnchor.constraint(equalToConstant: 38),
      glyph.centerXAnchor.constraint(equalTo: badge.centerXAnchor),
      glyph.centerYAnchor.constraint(equalTo: badge.centerYAnchor),
    ])
    let copy = stack(
      [label(title, 14, .semibold), label(detail, 12, .regular, .muted)], 5, vertical: true)
    return stack([badge, copy, spacer()], 13)
  }

  func sidebar() -> NSStackView {
    tabs.controlSize = .large
    tabs.segmentDistribution = .fillEqually
    tabs.selectedSegment = 0
    tabs.target = self
    tabs.action = #selector(change)
    team.placeholderString = "Team ID"
    team.isHidden = true
    prepareButton.target = self
    prepareButton.action = #selector(prepare)
    let setupTitle = stack([label("首次连接", 18, .semibold), spacer()])
    setupTitle.heightAnchor.constraint(equalToConstant: 27).isActive = true
    let flexible = NSView()
    flexible.setContentHuggingPriority(.init(1), for: .vertical)
    let hint = label("本机模式可复用已有服务，无需重新签名。", 12, .regular, .muted)
    group(
      setup,
      [
        setupTitle,
        step("cable.connector", "连接并解锁设备", "使用 USB 数据线，按提示信任这台 Mac。"),
        step("iphone", "开启开发者模式", "在设备的「隐私与安全性」中开启。"),
        step("hammer", "准备 WebDriverAgent", "已有 WDA 时，可直接点击顶部连接设备。"),
        line(), stack([label("开发环境", 13, .semibold), spacer(), environment]),
        team, stack([prepareButton, button("刷新环境", #selector(scan)), spacer()]),
        hint, flexible, line(),
        stack([
          label("没有连接设备？", 13, .medium, .muted), spacer(),
          button("打开图片", #selector(openImage), "photo"),
        ]),
      ])
    setup.spacing = 17
    group(
      inspect,
      [
        stack([
          button("识别文字", #selector(ocr), "text.viewfinder"),
          button("控件树", #selector(tree), "list.bullet.indent"),
          button("图片", #selector(openImage), "photo"), spacer(),
        ])
      ])
    bundle.placeholderString = "目标应用 Bundle ID"
    field.placeholderString = "发送到已聚焦的输入框"
    for input in [bundle, field] {
      input.bezelStyle = .roundedBezel
      input.controlSize = .large
    }
    group(
      replay,
      [
        stack([field, button("发送", #selector(sendText))]),
        stack([
          button("录制", #selector(begin), "record.circle"), button("生成用例", #selector(end)),
          button("回放一次", #selector(play)), spacer(),
        ]),
      ])
    group(
      performance,
      [
        stack([
          button("采样 15 秒", #selector(profile)), button("授权归档", #selector(archive)),
          button("追踪 5 秒", #selector(trace)), spacer(),
        ])
      ])
    let scroll = NSScrollView(frame: NSRect(x: 0, y: 0, width: 349, height: 100))
    scroll.hasVerticalScroller = true
    output.frame = scroll.contentView.bounds
    scroll.documentView = output
    output.maxSize = NSSize(width: CGFloat.greatestFiniteMagnitude, height: CGFloat.greatestFiniteMagnitude)
    output.isEditable = false
    output.isVerticallyResizable = true
    output.textContainer?.widthTracksTextView = true
    output.autoresizingMask = [.width]
    output.textContainerInset = NSSize(width: 10, height: 12)
    output.font = .monospacedSystemFont(ofSize: 12, weight: .regular)
    output.textColor = .ink
    output.backgroundColor = NSColor(rgb: 0xF5F7FC)
    scroll.backgroundColor = output.backgroundColor
    scroll.wantsLayer = true
    scroll.layer?.cornerRadius = 10
    scroll.heightAnchor.constraint(greaterThanOrEqualToConstant: 95).isActive = true
    scroll.setContentHuggingPriority(.init(1), for: .vertical)
    output.string = "操作结果将显示在这里。"
    group(
      console,
      [
        stack([
          label("操作结果", 14, .semibold), spacer(), button("复制", #selector(copyResult)),
          button("导出", #selector(save)),
        ]), scroll,
      ])
    let jobs = stack([button("停止任务", #selector(stop)), button("查看报告", #selector(report)), spacer()])
    self.jobs = jobs
    let side = NSStackView()
    group(side, [tabs, setup, inspect, bundle, replay, performance, jobs, console])
    side.spacing = 18
    change()
    return side
  }

  @objc func change() {
    let index = tabs.selectedSegment
    setup.isHidden = index != 0
    inspect.isHidden = index != 1
    bundle.isHidden = index < 2
    replay.isHidden = index != 2
    performance.isHidden = index != 3
    console.isHidden = index == 0
    jobs?.isHidden = index < 2
  }
  var jobs: NSView?
  func reveal() {
    if tabs.selectedSegment == 0 {
      tabs.selectedSegment = 1
      change()
    }
  }
  @objc func copyResult() {
    NSPasteboard.general.clearContents()
    NSPasteboard.general.setString(output.string, forType: .string)
  }
  @objc func switchConnection() {
    if connected { disconnect() } else { connect() }
  }
  func applicationDidFinishLaunching(_ notification: Notification) {
    window.title = "Mirror Copilot for iOS"
    window.titleVisibility = .hidden
    window.titlebarAppearsTransparent = true
    window.appearance = NSAppearance(named: .aqua)
    window.backgroundColor = NSColor(rgb: 0xF7F8FC)
    device.addItem(withTitle: "localhost")
    device.lastItem?.title = "本机 WDA · localhost"
    info.lineBreakMode = .byTruncatingTail
    info.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
    window.isReleasedWhenClosed = false
    window.minSize = NSSize(width: 1050, height: 705)
    toggle.target = self
    toggle.action = #selector(mode)
    toggle.isEnabled = false
    connectButton.target = self
    connectButton.action = #selector(switchConnection)
    device.widthAnchor.constraint(equalToConstant: 192).isActive = true
    device.controlSize = .large
    let brand = stack(
      [
        symbol("rectangle.on.rectangle.angled", 23, .accent), label("Mirror Copilot", 19, .bold),
        label("for iOS", 15, .medium, .muted),
      ], 7)
    let refreshButton = button("", #selector(scan), "arrow.clockwise")
    refreshButton.toolTip = "刷新设备"
    let header = stack([
      brand, spacer(), device, refreshButton, connectButton, toggle, spacer(),
      button("接入 MCP", #selector(config), "chevron.left.forwardslash.chevron.right"),
    ])
    let side = sidebar()
    let panel = NSView()
    panel.wantsLayer = true
    panel.layer?.cornerRadius = 18
    panel.layer?.backgroundColor = NSColor.white.cgColor
    panel.layer?.borderWidth = 1
    panel.layer?.borderColor = NSColor.line.cgColor
    panel.addSubview(side)
    let footer = stack([
      symbol("info.circle", 13, .muted), info, spacer(),
      button("诊断", #selector(diagnose), "waveform.path.ecg"),
      label("v0.2.0", 12, .medium, .muted),
    ])
    preview.imageScaling = .scaleProportionallyUpOrDown
    preview.gesture = { [weak self] args in
      guard let self, self.enabled else { return }
      self.call(args["end_x"] == nil ? "tap" : "swipe", args)
    }
    stage.addSubview(preview)
    let root = window.contentView!
    for view in [header, stage, panel, footer] {
      root.addSubview(view)
      view.translatesAutoresizingMaskIntoConstraints = false
    }
    side.translatesAutoresizingMaskIntoConstraints = false
    preview.translatesAutoresizingMaskIntoConstraints = false
    NSLayoutConstraint.activate([
      header.heightAnchor.constraint(equalToConstant: 40),
      header.topAnchor.constraint(equalTo: root.topAnchor, constant: 4),
      header.leadingAnchor.constraint(equalTo: root.leadingAnchor, constant: 23),
      header.trailingAnchor.constraint(equalTo: root.trailingAnchor, constant: -23),
      stage.leadingAnchor.constraint(equalTo: header.leadingAnchor),
      stage.topAnchor.constraint(equalTo: header.bottomAnchor, constant: 18),
      stage.bottomAnchor.constraint(equalTo: footer.topAnchor, constant: -9),
      preview.leadingAnchor.constraint(equalTo: stage.leadingAnchor, constant: 6),
      preview.topAnchor.constraint(equalTo: stage.topAnchor, constant: 6),
      preview.trailingAnchor.constraint(equalTo: stage.trailingAnchor, constant: -6),
      preview.bottomAnchor.constraint(equalTo: stage.bottomAnchor, constant: -6),
      panel.widthAnchor.constraint(equalToConstant: 389),
      panel.leadingAnchor.constraint(equalTo: stage.trailingAnchor, constant: 18),
      panel.trailingAnchor.constraint(equalTo: header.trailingAnchor),
      panel.topAnchor.constraint(equalTo: stage.topAnchor),
      panel.bottomAnchor.constraint(equalTo: stage.bottomAnchor),
      side.topAnchor.constraint(equalTo: panel.topAnchor, constant: 20),
      side.leadingAnchor.constraint(equalTo: panel.leadingAnchor, constant: 20),
      side.trailingAnchor.constraint(equalTo: panel.trailingAnchor, constant: -20),
      side.bottomAnchor.constraint(lessThanOrEqualTo: panel.bottomAnchor, constant: -20),
      footer.heightAnchor.constraint(equalToConstant: 34),
      footer.bottomAnchor.constraint(equalTo: root.bottomAnchor, constant: -9),
      footer.leadingAnchor.constraint(equalTo: header.leadingAnchor),
      footer.trailingAnchor.constraint(equalTo: header.trailingAnchor),
    ])
    let expand = side.bottomAnchor.constraint(equalTo: panel.bottomAnchor, constant: -20)
    expand.priority = .init(255)
    expand.isActive = true
    #if SNAPSHOT
      if let n = Int(ProcessInfo.processInfo.environment["PAGE"] ?? "0") {
        tabs.selectedSegment = n
        change()
      }
      prepareButton.title = "获取 Xcode"
      environment.stringValue = "未安装 Xcode"
      info.stringValue = "未检测到完整 Xcode · 可打开图片或连接已有 WDA"
      root.layoutSubtreeIfNeeded()
      guard let rep = root.bitmapImageRepForCachingDisplay(in: root.bounds) else { exit(2) }
      root.cacheDisplay(in: root.bounds, to: rep)
      let bitmap = NSBitmapImageRep(
        bitmapDataPlanes: nil, pixelsWide: Int(root.bounds.width),
        pixelsHigh: Int(root.bounds.height), bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true,
        isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
      NSGraphicsContext.saveGraphicsState()
      NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)
      window.backgroundColor.setFill()
      root.bounds.fill()
      NSImage(cgImage: rep.cgImage!, size: root.bounds.size).draw(
        in: root.bounds, from: .zero, operation: .sourceOver, fraction: 1)
      NSGraphicsContext.restoreGraphicsState()
      try! bitmap.representation(using: .png, properties: [:])!.write(
        to: URL(fileURLWithPath: "build/layout.png"))
      exit(0)
    #else
      window.center()
      window.makeKeyAndOrderFront(nil)
      NSApp.activate(ignoringOtherApps: true)
      do {
        try bridge.start()
        scan()
      } catch {
        reveal()
        output.string = error.localizedDescription
      }
      timer = Timer.scheduledTimer(
        timeInterval: 0.08, target: self, selector: #selector(refresh), userInfo: nil, repeats: true
      )
    #endif
  }
  func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
  func applicationWillTerminate(_ notification: Notification) { bridge.stop() }
  func show(_ value: JSON) {
    reveal()
    if let data = try? JSONSerialization.data(
      withJSONObject: value, options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes])
    {
      output.string = String(decoding: data, as: UTF8.self)
    }
  }
  func confirm(_ title: String, _ body: String) -> Bool {
    let alert = NSAlert()
    alert.messageText = title
    alert.informativeText = body
    alert.addButton(withTitle: "继续")
    alert.addButton(withTitle: "取消")
    return alert.runModal() == .alertFirstButtonReturn
  }
  @objc func scan() {
    bridge.send(["cmd": "scan"]) { [self] r in
      if let error = r["error"] as? String {
        info.stringValue = error
        return
      }
      let selection = device.titleOfSelectedItem
      device.removeAllItems()
      device.addItems(withTitles: (r["devices"] as? [String] ?? []) + ["本机 WDA · localhost"])
      if connected, let selection { device.selectItem(withTitle: selection) }
      let teams = r["teams"] as? [String] ?? []
      team.removeAllItems()
      team.addItems(withObjectValues: teams)
      if teams.count == 1 { team.stringValue = teams[0] }
      hasXcode = r["xcode"] as? Bool ?? false
      environment.stringValue = hasXcode ? "已找到 Xcode" : "未安装 Xcode"
      prepareButton.title = hasXcode ? "准备 WDA" : "获取 Xcode"
      team.isHidden = !hasXcode || teams.count == 1
      info.stringValue = hasXcode ? "已检测到 Xcode" : "未检测到完整 Xcode · 可打开图片或连接已有 WDA"
    }
  }
  @objc func prepare() {
    guard hasXcode else {
      NSWorkspace.shared.open(URL(string: "https://apps.apple.com/app/xcode/id497799835")!)
      return
    }
    guard let serial = device.titleOfSelectedItem, !serial.hasSuffix("localhost") else {
      info.stringValue = "请先选择 USB 设备。"
      return
    }
    guard team.stringValue.count == 10 else {
      info.stringValue = "请在 Xcode 登录 Apple 账号，刷新环境或填写 10 位 Team ID"
      return
    }
    if confirm(
      "准备 WebDriverAgent",
      "使用团队 \(team.stringValue) 自动签名。Xcode 可向 Apple 注册设备、更新描述文件并在 \(serial) 安装和启动测试 Runner。")
    {
      polling = true
      bridge.send(["cmd": "prepare", "serial": serial, "team": team.stringValue], done: display)
    }
  }
  @objc func connect() {
    guard let serial = device.titleOfSelectedItem else { return }
    last = 0
    preview.image = nil
    enabled = false
    polling = true
    bridge.send(
      ["cmd": "connect", "serial": serial.hasSuffix("localhost") ? "localhost" : serial],
      done: display)
  }
  @objc func disconnect() {
    polling = false
    enabled = false
    preview.image = nil
    toggle.isEnabled = false
    bridge.send(["cmd": "disconnect"], done: display)
  }
  @objc func mode() {
    if enabled || confirm("开启 15 分钟自动测试？", "本机完整 MCP、CLI 和画面操作将能点击、滑动、输入及回放。请只在可信测试环境使用。") {
      bridge.send(["cmd": enabled ? "revoke" : "enable"], done: display)
    }
  }
  @objc func refresh() {
    guard polling else { return }
    bridge.send(["cmd": "frame", "last": last], preview: true, done: display)
  }
  func display(_ r: JSON) {
    if let error = r["error"] as? String {
      if error.contains("refused") || error.contains("USB") {
        polling = false
        tabs.selectedSegment = 0
        change()
        info.stringValue = "未找到 WDA · 请检查设备，或在连接面板准备 WDA"
        return
      }
      reveal()
      info.stringValue = "连接异常 · 请检查设备和 WDA"
      output.string = error
      return
    }
    let live = r["connected"] as? Bool == true
    if live && !connected { reveal() }
    connected = live
    let nextTitle = live ? "断开连接" : "连接设备"
    if connectButton.title != nextTitle { connectButton.title = nextTitle }
    stage.empty = !live
    enabled = live && r["mode"] as? String == "test"
    toggle.title = enabled ? "切回观看模式" : "开启自动测试"
    toggle.isEnabled = live
    device.isEnabled = !live
    let health = r["health"] as? JSON ?? [:]
    let source = health["source"] as? String ?? ""
    let fps = health["fps"] as? Double ?? 0
    let notice = r["recording"] as? Bool == true ? " · 录制中" : ""
    let setup = r["setup"] as? String ?? ""
    let error = health["error"] as? String ?? ""
    info.stringValue =
      live
      ? "\(enabled ? "自动测试":"观看模式") · \(source) · \(String(format:"%.1f",fps)) fps\(notice)"
      : [setup, error].filter { !$0.isEmpty }.first ?? "尚未收到画面"
    if !live { preview.image = nil }
    if let encoded = r["image"] as? String, let data = Data(base64Encoded: encoded),
      let frame = NSBitmapImageRep(data: data)
    {
      let size = NSSize(width: frame.pixelsWide, height: frame.pixelsHigh)
      frame.size = size
      let image = NSImage(size: size)
      image.addRepresentation(frame)
      preview.image = image
      last = r["seq"] as? Int ?? 0
    }
  }
  func call(_ name: String, _ args: JSON = [:]) {
    bridge.send(["cmd": "call", "name": name, "args": args]) { [self] result in
      if let run = result["run_id"] as? String { id = run }
      if name == "ocr", let lines = result["lines"] as? [JSON] {
        reveal()
        output.string = lines.compactMap { $0["text"] as? String }.joined(separator: "\n")
        if output.string.isEmpty { output.string = "没有识别到文字" }
        return
      }
      show(result["plan"] as? JSON ?? result)
    }
  }
  @objc func config() {
    show([
      "mcpServers": [
        "ios-copilot": ["command": Runtime.executable.path, "args": ["mcp", "--lite"]]
      ]
    ])
  }
  @objc func ocr() { call("ocr") }
  @objc func tree() { call("ui_state") }
  @objc func diagnose() { call("diagnose") }
  @objc func begin() { call("case_record_start", ["package": bundle.stringValue]) }
  @objc func end() { call("case_record_stop") }
  @objc func profile() { call("profile_start", ["package": bundle.stringValue]) }
  @objc func archive() {
    if confirm(
      "允许本次自动测试保存性能报告和追踪？", "本机客户端可通过 Xcode 对前台进程采集短时 Time Profiler 追踪。报告可能含进程及设备信息。切回观看模式撤销授权。")
    {
      bridge.send(["cmd": "archive"], done: display)
    }
  }
  @objc func trace() {
    call(
      "profile_start",
      ["package": bundle.stringValue, "archive": true, "trace_seconds": 5, "seconds": 8])
  }
  @objc func report() { call("profile_report", ["run_id": id]) }
  @objc func stop() { call("profile_stop", ["run_id": id]) }
  @objc func sendText() {
    guard enabled else { return }
    call("send_text", ["text": field.stringValue])
    field.stringValue = ""
  }
  @objc func play() {
    guard let plan = (try? JSONSerialization.jsonObject(with: Data(output.string.utf8))) as? JSON,
      let steps = plan["steps"] as? [JSON], let package = plan["package"] as? String
    else {
      output.string = "请先录制并生成用例。"
      return
    }
    if confirm("回放一次", "请核对右侧用例。将对 \(package) 发送 \(steps.count) 步操作。") {
      call("regression_start", ["plan": plan, "confirm": true])
    }
  }
  @objc func save() {
    let panel = NSSavePanel()
    panel.nameFieldStringValue = "result.json"
    if panel.runModal() == .OK, let url = panel.url {
      do { try output.string.write(to: url, atomically: true, encoding: .utf8) } catch {
        output.string = error.localizedDescription
      }
    }
  }
  @objc func openImage() {
    guard !enabled else {
      reveal()
      output.string = "请先切回观看模式。"
      return
    }
    let panel = NSOpenPanel()
    panel.allowedContentTypes = [.png, .jpeg]
    guard panel.runModal() == .OK, let url = panel.url else { return }
    disconnect()
    Task {
      do {
        let screen = try Screen(Data(contentsOf: url))
        let lines = try await Task.detached { try screen.recognize() }.value
        guard !polling else { return }
        reveal()
        stage.empty = false
        preview.image = NSImage(cgImage: screen.image, size: .zero)
        info.stringValue = "本地图片 · 仅当前窗口"
        output.string = lines.map { $0.text }.joined(separator: "\n")
      } catch { output.string = error.localizedDescription }
    }
  }
}
