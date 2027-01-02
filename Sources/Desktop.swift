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
  let semantic = NSButton(checkboxWithTitle: "语义录制 · 含按钮标签", target:nil, action:nil)
  let matrix = NSButton(checkboxWithTitle: "环境矩阵", target:nil, action:nil)
  let evidence = NSButton(checkboxWithTitle: "视频证据包", target:nil, action:nil)
  let field = NSTextField()
  let modes = NSSegmentedControl(
    labels: ["手动操作", "自动测试", "观看模式"].map(tr), trackingMode: .selectOne, target: nil, action: nil)
  let connectButton = Action("连接设备", icon: "cable.connector", primary: true)
  let tabs = NSSegmentedControl(
    labels: ["连接", "识别", "自动化", "性能", "应用"].map(tr), trackingMode: .selectOne, target: nil,
    action: nil)
  let setup = NSStackView()
  let inspect = NSStackView()
  let replay = NSStackView()
  let performance = NSStackView()
  let console = NSStackView()
  let environment = label("检查中", 12, .medium, .accent)
  let prepareButton = Action("准备 WDA", icon: "wrench.and.screwdriver")
  let apps = NSStackView()
  let areaNote = label("", 12, .medium, .accent), historyNote = label("", 12, .medium, .muted)
  let automationNote = label("", 12, .medium, .muted), profileNote = label("", 12, .medium, .muted)
  let simNote = label("", 12, .medium, .muted), videoNote = label("", 12, .medium, .muted)
  var shortcuts = [String: Action]()
  var recording = false, archived = false, bound = false, video = false, local = false
  var history = false
  var folds = [NSButton]()
  let visualRows = NSStackView(), historyRows = NSStackView()
  var selecting = false {
    didSet {
      preview.selecting = selecting
      if selecting {
        visualRows.isHidden = false
        window.makeFirstResponder(preview)
      }
    }
  }
  var region: [Int]?
  var conditions: [JSON] = []
  var generation: UInt32 = 0
  let rate = NSPopUpButton()
  var last = 0
  var enabled = false
  var manual = false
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
    buildPanels()
    bundle.placeholderString = tr("目标应用 Bundle ID")
    field.placeholderString = tr("发送到已聚焦的输入框")
    for input in [bundle, field] {
      input.bezelStyle = .roundedBezel
      input.controlSize = .large
    }
    let scroll = NSScrollView(frame: NSRect(x: 0, y: 0, width: 349, height: 100))
    scroll.hasVerticalScroller = true
    output.frame = scroll.contentView.bounds
    scroll.documentView = output
    output.maxSize = NSSize(
      width: CGFloat.greatestFiniteMagnitude, height: CGFloat.greatestFiniteMagnitude)
    output.isEditable = true
    output.isRichText = false
    output.isAutomaticQuoteSubstitutionEnabled = false
    output.isAutomaticDashSubstitutionEnabled = false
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
    scroll.heightAnchor.constraint(greaterThanOrEqualToConstant: 58).isActive = true
    scroll.setContentHuggingPriority(.init(1), for: .vertical)
    output.string = ""
    group(
      console,
      [
        stack([
          label("操作结果", 14, .semibold), spacer(), button("复制", #selector(copyResult)),
          button("导出", #selector(save)),
        ]), scroll,
      ])
    let jobs = row(shortcut("停止任务", "stop", "stop.circle"), shortcut("查看报告", "report", "doc.text"))
    self.jobs = jobs
    let side = NSStackView()
    group(side, [tabs, setup, inspect, bundle, replay, performance, apps, jobs, console])
    side.spacing = 12
    console.spacing = 8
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
    apps.isHidden = index != 4
    jobs?.isHidden = index != 2 && index != 3
    selecting = false
    updatePanel()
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
    device.lastItem?.title = tr("本机 WDA · localhost")
    info.lineBreakMode = .byTruncatingTail
    info.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
    window.isReleasedWhenClosed = false
    window.minSize = NSSize(width: 1050, height: 705)
    modes.selectedSegment = 0
    modes.toolTip = "手动仅限桌面操作，自动测试允许 Full MCP 和 CLI 控制，观看仅可读屏"
    modes.target = self
    modes.action = #selector(mode)
    modes.isEnabled = false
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
      brand, spacer(), device, refreshButton, connectButton, spacer(),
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
    rate.addItems(withTitles: ["10 fps", "20 fps", "30 fps"])
    rate.selectItem(at: 2)
    rate.target = self
    rate.action = #selector(changeRate)
    rate.toolTip = tr("目标帧率")
    let footer = stack([
      modes, rate, info, spacer(),
      button("工具", #selector(tools(_:)), "slider.horizontal.3"),
      button("诊断", #selector(diagnose), "waveform.path.ecg"),
      label("v1.1.0", 12, .medium, .muted),
    ])
    preview.imageScaling = .scaleProportionallyUpOrDown
    preview.cancelSelection = { [weak self] in
      self?.selecting = false
      self?.updatePanel()
    }
    preview.gesture = { [weak self] args in
      guard let self else { return }
      if selecting {
        guard let x = args["x"] as? Int, let y = args["y"] as? Int else { return }
        let endX = args["end_x"] as? Int ?? x
        let endY = args["end_y"] as? Int ?? y
        region = [min(x, endX), min(y, endY), abs(endX - x) + 1, abs(endY - y) + 1]
        preview.selection = region
        selecting = false
        updatePanel()
        return
      }
      self.input(args["end_x"] == nil ? "tap" : "swipe", args)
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
      panel.widthAnchor.constraint(equalToConstant: 414),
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
      if tabs.selectedSegment > 0,
        let data = try? Data(contentsOf: URL(fileURLWithPath: "build/01-ready.png"))
      {
        display([
          "connected": true, "mode": "manual", "image": data.base64EncodedString(),
          "serial": "localhost", "health": ["source": "MJPEG", "fps": 9.3],
        ])
      } else {
        prepareButton.title = tr("获取 Xcode")
        environment.stringValue = tr("未安装 Xcode")
        info.stringValue = "未检测到完整 Xcode · 可打开图片或连接已有 WDA"
      }
      if ProcessInfo.processInfo.environment["COMPACT"] == "1" {
        window.setContentSize(NSSize(width: 1050, height: 677))
      }
      if ProcessInfo.processInfo.environment["EXPANDED"] == "1" {
        historyRows.isHidden = false
        refreshArrows()
      }
      root.layoutSubtreeIfNeeded()
      precondition(
        side.frame.maxY <= panel.bounds.maxY + 1 && side.frame.minY >= -1, "Panel overflow")
      #if PANEL_TEST
        if tabs.selectedSegment == 1 { checkSidebar() }
      #endif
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
        bridge.frames.present = { [weak self] packet, cg in
          guard let self, self.polling, self.generation == packet.generation,
            packet.sequence > self.last
          else { return }
          self.present(NSBitmapImageRep(cgImage: cg), sequence: Int(packet.sequence))
        }
        try bridge.start()
        scan()
      } catch {
        reveal()
        output.string = error.localizedDescription
      }
      timer = Timer.scheduledTimer(
        timeInterval: 0.35, target: self, selector: #selector(refresh), userInfo: nil, repeats: true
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
    alert.messageText = tr(title)
    alert.informativeText = tr(body)
    alert.addButton(withTitle: tr("继续"))
    alert.addButton(withTitle: tr("取消"))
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
      device.addItems(withTitles: (r["devices"] as? [String] ?? []) + [tr("本机 WDA · localhost")])
      if connected, let selection { device.selectItem(withTitle: selection) }
      let teams = r["teams"] as? [String] ?? []
      team.removeAllItems()
      team.addItems(withObjectValues: teams)
      if teams.count == 1 { team.stringValue = teams[0] }
      hasXcode = r["xcode"] as? Bool ?? false
      environment.stringValue = hasXcode ? tr("已找到 Xcode") : tr("未安装 Xcode")
      prepareButton.title = hasXcode ? tr("准备 WDA") : tr("获取 Xcode")
      team.isHidden = !hasXcode || teams.count == 1
      info.stringValue = hasXcode ? tr("已检测到 Xcode") : "未检测到完整 Xcode · 可打开图片或连接已有 WDA"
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
    generation &+= 1
    last = 0
    preview.image = nil
    enabled = false
    polling = true
    bridge.send(
      [
        "cmd": "connect", "generation": generation,
        "serial": serial.hasSuffix("localhost") ? "localhost" : serial,
      ],
      done: display)
  }
  @objc func disconnect() {
    polling = false
    enabled = false
    preview.image = nil
    modes.isEnabled = false
    bridge.send(["cmd": "disconnect"], done: display)
  }
  @objc func mode() {
    let selected = modes.selectedSegment
    let previous = enabled ? 1 : (manual ? 0 : 2)
    modes.selectedSegment = previous
    guard connected, selected != previous, (0...2).contains(selected) else { return }
    if selected == 1 && !confirm("开启 15 分钟自动测试？", "完整 MCP 和 CLI 将能点击、滑动、输入及回放。切换到手动操作或观看模式即可撤销。") {
      return
    }
    preview.origin = nil
    selecting = false
    bridge.send(["cmd": ["manual", "enable", "revoke"][selected]], done: display)
  }
  func input(_ name: String, _ args: JSON) {
    guard connected, manual || enabled else {
      output.string = "请先连接设备并选择手动操作或自动测试。"
      return
    }
    bridge.send(["cmd": "input", "name": name, "args": args]) { [self] result in
      if let error = result["error"] as? String { output.string = error }
    }
  }
  @objc func changeRate() {
    rate.isEnabled = false
    bridge.send(["cmd": "fps", "fps": 10 * (rate.indexOfSelectedItem + 1)]) { [self] r in
      rate.isEnabled = true
      display(r)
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
    if let target = r["target_fps"] as? Int, rate.indexOfSelectedItem != target / 10 - 1 {
      rate.selectItem(at: target / 10 - 1)
    }
    let previous = [history, recording, archived, bound, video, local, connected, enabled, manual]
    history = r["history"] as? Bool == true
    recording = r["recording"] as? Bool == true
    archived = r["archive"] as? Bool == true
    bound = r["simulator_bound"] as? Bool == true
    video = r["video"] as? Bool == true
    local = r["serial"] as? String == "localhost"
    let live = r["connected"] as? Bool == true
    if live && !connected { reveal() }
    connected = live
    let nextTitle = tr(live ? "断开连接" : "连接设备")
    if connectButton.title != nextTitle { connectButton.title = nextTitle }
    stage.empty = !live
    enabled = live && r["mode"] as? String == "test"
    manual = live && r["mode"] as? String == "manual"
    modes.selectedSegment = !live || manual ? 0 : (enabled ? 1 : 2)
    if history && !previous[0] {
      historyRows.isHidden = false
      refreshArrows()
    }
    if !enabled { id = "" }
    defer {
      if previous != [
        history, recording, archived, bound, video, local, connected, enabled, manual,
      ] {
        updatePanel()
      }
    }
    modes.isEnabled = live
    device.isEnabled = !live
    rate.isEnabled = !live || manual || enabled
    let health = r["health"] as? JSON ?? [:]
    let source = health["source"] as? String ?? ""
    let fps = health["fps"] as? Double ?? 0
    let notice = r["recording"] as? Bool == true ? " · 录制中" : ""
    let setup = r["setup"] as? String ?? ""
    let error = health["error"] as? String ?? ""
    info.stringValue =
      live
      ? "\(tr(enabled ? "自动测试" : (manual ? "手动操作" : "观看模式"))) · \(source) · \(String(format:"%.1f",fps)) fps\(notice)"
      : [setup, error].filter { !$0.isEmpty }.first ?? "尚未收到画面"
    if !live {
      preview.image = nil
      preview.selection = nil
      region = nil
      conditions = []
      selecting = false
    }
    if let encoded = r["image"] as? String, let data = Data(base64Encoded: encoded),
      let frame = NSBitmapImageRep(data: data)
    {
      present(frame, sequence: r["seq"] as? Int ?? 0)
    }
  }

  func present(_ frame: NSBitmapImageRep, sequence: Int) {
    stage.empty = false
    let size = NSSize(width: frame.pixelsWide, height: frame.pixelsHigh)
    frame.size = size
    let image = NSImage(size: size)
    image.addRepresentation(frame)
    if preview.image?.size != size {
      preview.selection = nil
      region = nil
      updatePanel()
    }
    preview.image = image
    last = sequence
  }
  func call(_ name: String, _ args: JSON = [:]) {
    bridge.send(["cmd": "call", "name": name, "args": args]) { [self] result in
      if let run = result["run_id"] as? String {
        id = run
        updatePanel()
      }
      if name == "ocr" || name == "timeline", let lines = result["lines"] as? [JSON] {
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
  @objc func begin() { call("case_record_start", ["package": bundle.stringValue, "semantic": semantic.state == .on]) }
  @objc func end() { call("case_record_stop") }
  @objc func profile() { call("profile_start", ["package": bundle.stringValue]) }
  @objc func archive() {
    if confirm(
      "允许本次自动测试保存性能报告和追踪？",
      "允许已绑定模拟器录屏、读取应用日志与崩溃摘要。本机客户端可通过 Xcode 对前台进程采集短时 Time Profiler 追踪。报告可能含进程及设备信息。退出自动测试即撤销授权。")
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
    guard connected, manual || enabled, !field.stringValue.isEmpty else { return }
    input("send_text", ["text": field.stringValue])
    field.stringValue = ""
  }
  @objc func play() {
    guard let plan = (try? JSONSerialization.jsonObject(with: Data(output.string.utf8))) as? JSON,
      let steps = plan["steps"] as? [JSON], let package = (plan["package"] as? String) ?? (plan["package"] as? JSON)?["ios"] as? String
    else {
      output.string = "请先录制并生成用例。"
      return
    }
    if confirm("回放一次", "请核对右侧用例。将对 \(package) 发送 \(steps.count) 步操作。") {
      call("regression_start", ["plan": plan, "confirm": true, "metrics": true,
        "matrix": matrix.state == .on, "video": evidence.state == .on])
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
      output.string = "请先退出自动测试。"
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
