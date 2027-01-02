import AppKit

extension Desktop {
  @objc func tools(_ sender: NSButton) {
    let menu = NSMenu()
    let groups: [[(String, String)]] = [
      [
        ("新建窗口", "new"), ("模拟器", "simulators"), ("启动模拟器", "boot"), ("Simulator WDA", "runner"),
        ("授权模拟器管理", "bind"),
      ],
      [
        (history ? "停止回看并清空" : "开启画面回看", "history"), ("操作轨迹", "timeline"), ("历史画面", "capture"),
        ("历史帧 OCR", "past"),
        ("建立基准", "baseline"), ("等待稳定", "stable"), ("等待变化", "response"),
      ],
      [
        ("打开图片", "openImage"), ("框选区域", "select"), ("清除选区", "clear"), ("区域 OCR", "ocr"),
        ("查找颜色", "find_color"),
        ("匹配模板", "find_image"), ("对比基准", "compare"), ("编辑断言", "assert"), ("导入 JSON", "import"),
        ("运行用例", "run_case"), ("执行并验证", "act_and_verify"), ("连续操作", "sequence"),
      ],
      [
        ("启动应用", "start_app"), ("停止应用", "stop_app"), ("安装应用", "install_app"),
        ("卸载应用", "uninstall_app"), ("打开外链", "launch_link"),
      ],
      [
        ("进程采样", "runtime"), ("应用日志", "read_log"), ("崩溃摘要", "crash_reports"),
        ("录屏 15 秒", "video_start"), ("停止录屏", "video_stop"), ("性能对比", "regression_compare"),
        ("HTML 报告", "html"),
      ],
    ]
    for (index, group) in groups.enumerated() {
      let title = tr(["连接", "操作轨迹", "识别", "应用管理", "性能"][index])
      let section = NSMenu()
      menu.setSubmenu(section, for: menu.addItem(withTitle: title, action: nil, keyEquivalent: ""))
      for (label, key) in group {
        let item = section.addItem(
          withTitle: tr(label), action: #selector(toolSelected), keyEquivalent: "")
        item.target = self
        item.representedObject = key
      }
    }
    let languages = NSMenu()
    for name in languageNames {
      let item = languages.addItem(
        withTitle: name, action: #selector(languageSelected), keyEquivalent: "")
      item.target = self
      item.state = name == languageNames[languageIndex] ? .on : .off
    }
    menu.setSubmenu(
      languages, for: menu.addItem(withTitle: "Language", action: nil, keyEquivalent: ""))
    menu.popUp(positioning: nil, at: NSPoint(x: 0, y: sender.bounds.height), in: sender)
  }

  func prompt(_ title: String, _ initial: String = "") -> String? {
    let alert = NSAlert()
    alert.messageText = title
    let input = NSTextField(string: initial)
    input.frame = NSRect(x: 0, y: 0, width: 340, height: 28)
    alert.accessoryView = input
    alert.window.initialFirstResponder = input
    alert.addButton(withTitle: tr("继续"))
    alert.addButton(withTitle: tr("取消"))
    guard alert.runModal() == .alertFirstButtonReturn, !input.stringValue.isEmpty else {
      return nil
    }
    return input.stringValue
  }

  // Offer recent times rather than making the user copy a transient capture ID.
  func chooseFrame(_ title: String, ocr: Bool) {
    bridge.send(["cmd": "call", "name": "timeline"]) { [self] result in
      guard let frames = result["frames"] as? [JSON], !frames.isEmpty else {
        if result["error"] != nil {
          show(result)
        } else {
          reveal()
          output.string = tr("暂无历史画面")
        }
        return
      }
      let menu = NSPopUpButton()
      for frame in frames.reversed() {
        guard let age = frame["age_ms"] as? Int, let id = frame["capture_id"] as? Int else {
          continue
        }
        menu.addItem(withTitle: String(format: "− %.2f s    ·    #%d", Double(age) / 1000, id))
        menu.lastItem?.tag = id
      }
      menu.sizeToFit()
      let picker = NSAlert()
      picker.messageText = title
      picker.accessoryView = menu
      picker.addButton(withTitle: tr("继续"))
      picker.addButton(withTitle: tr("取消"))
      guard picker.runModal() == .alertFirstButtonReturn, let id = menu.selectedItem?.tag else {
        return
      }
      if ocr {
        call("timeline", ["capture_id": id, "ocr": true])
        return
      }
      bridge.send(["cmd": "call", "name": "timeline", "args": ["capture_id": id]]) { [self] r in
        guard let encoded = r["data"] as? String, let bytes = Data(base64Encoded: encoded),
          let image = NSImage(data: bytes)
        else {
          show(r)
          return
        }
        let alert = NSAlert()
        alert.messageText = title + " #" + String(id)
        let view = NSImageView(frame: NSRect(x: 0, y: 0, width: 350, height: 420))
        view.imageScaling = .scaleProportionallyUpOrDown
        view.image = image
        alert.accessoryView = view
        alert.runModal()
      }
    }
  }

  func selectArea() {
    tabs.selectedSegment = 1
    change()
    selecting = true
    updatePanel()
  }
  @objc func assertionEditor() { editAssertion() }
  func editAssertion() {
    let dialog = NSAlert()
    dialog.messageText = tr("编辑断言")
    let kind = NSPopUpButton()
    kind.addItems(withTitles: ["OCR", "UI", "#RRGGBB", tr("对比基准"), tr("匹配模板")])
    let input = NSTextField()
    input.placeholderString = "Text / #RRGGBB"
    let match = NSPopUpButton()
    match.addItems(withTitles: ["AND", "OR"])
    let absent = NSButton(checkboxWithTitle: "NOT", target: nil, action: nil)
    let form = stack([stack([kind, match, absent]), input], 10, vertical: true)
    input.widthAnchor.constraint(equalToConstant: 330).isActive = true
    form.frame = NSRect(x: 0, y: 0, width: 340, height: 70)
    dialog.accessoryView = form
    dialog.informativeText =
      "ROI: " + (region?.description ?? "Full") + " · " + String(conditions.count) + "/8"
    for title in ["添加", "验证", "清空", "取消"] { dialog.addButton(withTitle: tr(title)) }
    let choice = dialog.runModal()
    if choice == .alertThirdButtonReturn {
      conditions = []
      return
    }
    guard choice == .alertFirstButtonReturn || choice == .alertSecondButtonReturn else { return }
    let text = input.stringValue
    var c: JSON = ["absent": absent.state == .on]
    switch kind.indexOfSelectedItem {
    case 0:
      if !text.isEmpty {
        c["ocr"] = text
        c["region"] = region
      }
    case 1: if !text.isEmpty { c["ui"] = text }
    case 2:
      if !text.isEmpty {
        var spec: JSON = ["tool": "find_color", "color": text, "tolerance": 10]
        spec["region"] = region
        c["vision"] = spec
      }
    case 3:
      var spec: JSON = ["tool": "compare"]
      spec["region"] = region
      c["vision"] = spec
    default: if let region { c["vision"] = ["tool": "find_image", "template": region] as JSON }
    }
    if c.count > 1 && conditions.count < 8 { conditions.append(c) }
    guard !conditions.isEmpty else { return }
    let step: JSON = [
      "conditions": conditions, "mode": match.indexOfSelectedItem == 0 ? "all" : "any",
    ]
    if choice == .alertSecondButtonReturn {
      call("wait_visual", step)
    } else {
      show(["steps": [step]])
    }
  }

  @objc func toolSelected(_ sender: NSMenuItem) {
    guard let key = sender.representedObject as? String else { return }
    performTool(key, title: sender.title)
  }
  func performTool(_ key: String, title: String) {
    var args: JSON = [:]
    switch key {
    case "openImage": openImage()
    case "send": sendText()
    case "speed_start", "speed_set", "speed_status", "speed_release", "speed_stop":
      speedAction(key)
    case "approve_matrix":
      if confirm(title, "允许 60 秒内一次双轮回放。浅色标准字号、深色大字号，结束后恢复。") {
        bridge.send(["cmd":"approve_matrix"]) { [self] r in show(r) }
      }
    case "record": begin()
    case "finish": end()
    case "play": play()
    case "profile": profile()
    case "trace": trace()
    case "archive", "videoArchive": archive()
    case "report": report()
    case "stop": stop()
    case "new":
      let config = NSWorkspace.OpenConfiguration()
      config.createsNewApplicationInstance = true
      config.environment = ["MIRROR_WINDOW": "w" + UUID().uuidString.prefix(8).lowercased()]
      NSWorkspace.shared.openApplication(at: Bundle.main.bundleURL, configuration: config)
    case "history":
      if history || confirm(title, "最多缓存最近 8 秒画面与 100 次手势，允许本机只读客户端查询。") {
        bridge.send(["cmd": "history", "enabled": !history], done: display)
      }
    case "bind":
      if confirm(title, "允许本次自动测试管理前台应用所在模拟器的应用和外链。安装、卸载需另行确认。") {
        bridge.send(["cmd": "bind"], done: show)
      }
    case "boot", "runner":
      bridge.send(["cmd": "call", "name": "simulators"]) { [self] r in
        guard let list = r["devices"] as? [JSON] else {
          show(r)
          return
        }
        let stopped = list.filter {
          $0["state"] as? String == (key == "boot" ? "Shutdown" : "Booted")
        }
        let options = NSPopUpButton()
        for d in stopped {
          options.addItem(
            withTitle:
              "\(d["name"] ?? "") · \(d["runtime"] ?? "") · \(String(describing:d["udid"] ?? "").prefix(6))"
          )
        }
        guard !stopped.isEmpty else {
          show(r)
          return
        }
        let alert = NSAlert()
        alert.messageText = title
        options.sizeToFit()
        alert.accessoryView = options
        alert.addButton(withTitle: tr("继续"))
        alert.addButton(withTitle: tr("取消"))
        if alert.runModal() == .alertFirstButtonReturn {
          guard let udid = stopped[options.indexOfSelectedItem]["udid"] as? String else { return }
          if key == "runner" {
            guard !connected else { return }
            polling = true
            bridge.send(["cmd": "prepare", "serial": udid, "team": "sim"], done: display)
          } else {
            bridge.send(["cmd": "boot", "udid": udid], done: show)
          }
        }
      }
    case "capture", "past":
      chooseFrame(title, ocr: key == "past")
    case "select":
      selecting.toggle()
      if tabs.selectedSegment != 1 {
        tabs.selectedSegment = 1
        change()
        selecting = true
      }
      updatePanel()
    case "clear":
      selecting = false
      region = nil
      preview.selection = nil
      updatePanel()
    case "assert": editAssertion()
    case "baseline", "stable": call("observe", ["mode": key])
    case "find_image":
      guard let region else {
        selectArea()
        return
      }
      call(key, ["template": region, "tolerance": 10])
    case "find_color", "compare", "ocr", "response":
      args["region"] = region
      if key == "find_color" {
        guard let color = prompt("#RRGGBB", "#FFFFFF") else { return }
        args["color"] = color
        args["tolerance"] = 10
      }
      call(key, args)
    case "import", "load":
      let panel = NSOpenPanel()
      panel.allowedContentTypes = [.json]
      if panel.runModal() == .OK, let url = panel.url {
        do {
          guard try url.resourceValues(forKeys: [.fileSizeKey]).fileSize ?? 0 <= 1_048_576 else {
            throw CocoaError(.fileReadTooLarge)
          }
          let data = try Data(contentsOf: url)
          guard let json = try JSONSerialization.jsonObject(with: data) as? JSON else {
            throw CocoaError(.fileReadCorruptFile)
          }
          show(json)
        } catch {
          reveal()
          output.string = error.localizedDescription
        }
      }
    case "maestro":
      call("case_lab", ["operation": "maestro", "source": output.string])
    case "har", "junit":
      guard let data = try? JSONSerialization.jsonObject(with: Data(output.string.utf8)) else {
        show(["error": "Paste HAR or a report JSON array first."])
        return
      }
      if key == "har" {
        call("case_lab", ["operation": "network", "har": data])
        return
      }
      let args: JSON = ["operation": "evidence", "reports": (data as? [JSON]) ?? [data]]
      bridge.send(["cmd": "call", "name": "case_lab", "args": args]) { [self] r in
        show(r)
        guard let xml = r["junit"] as? String else { return }
        let panel = NSSavePanel()
        panel.nameFieldStringValue = "junit.xml"
        if panel.runModal() == .OK, let url = panel.url {
          do { try xml.write(to: url, atomically: true, encoding: .utf8) }
          catch { show(["error": error.localizedDescription]) }
        }
      }
    case "case_lab", "sequence", "act_and_verify", "regression_compare", "run_case":
      guard var plan = (try? JSONSerialization.jsonObject(with: Data(output.string.utf8))) as? JSON
      else {
        reveal()
        output.string = "Import or edit JSON first."
        return
      }
      if key == "sequence" || key == "act_and_verify" {
        guard confirm(title, "请核对右侧 JSON。操作将发送到当前设备。") else { return }
        if key == "sequence" { plan["confirm"] = true }
      }
      call(key, plan)
    case "html":
      bridge.send([
        "cmd": "call", "name": "profile_report", "args": ["run_id": id, "format": "html"],
      ]) { [self] r in
        guard let html = r["html"] as? String else {
          show(r)
          return
        }
        let panel = NSSavePanel()
        panel.nameFieldStringValue = "report.html"
        if panel.runModal() == .OK, let url = panel.url {
          do { try html.write(to: url, atomically: true, encoding: .utf8) } catch {
            show(["error": error.localizedDescription])
          }
        }
      }
    case "simulate_location", "simulate_notification":
      let location = key == "simulate_location"
      let hint = location ? "lat,lon · clear 清除定位。模拟器全局生效，直到清除" : "仅发送测试通知，请勿填写隐私信息"
      guard let package = prompt("Bundle ID", bundle.stringValue), let value = prompt(hint),
        confirm(title, package + " · " + value + "\n" + hint) else { return }
      let now = confirm("Run now?", "取消则保留 60 秒单次授权给 MCP 或 CLI。")
      bridge.send(["cmd": "approve_app", "name": key, "package": package, "value": value]) {
        [self] r in
        if now && r["package"] as? String == package {
          call(key, ["package": package, "value": value, "confirm": true])
        } else { show(r) }
      }
    case "launch_link":
      if let url = prompt(title, "https://") { call(key, ["url": url, "confirm": true]) }
    case "install_app", "uninstall_app":
      var path = ""
      if key == "install_app" {
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.applicationBundle]
        guard panel.runModal() == .OK, let url = panel.url else { return }
        path = url.path
      }
      guard
        let package = path.isEmpty
          ? prompt("Bundle ID", bundle.stringValue) : Bundle(path: path)?.bundleIdentifier,
        confirm(title, package + " · " + path + "\n仅授权一次，卸载会删除此应用的数据。")
      else { return }
      let now = confirm("Run now?", "继续将立即执行。取消则保留 60 秒单次授权给 MCP 或 CLI。")
      bridge.send(["cmd": "approve_app", "name": key, "package": package, "path": path]) {
        [self] r in
        if now && r["package"] as? String == package {
          call(key, ["package": package, "confirm": true])
        } else {
          show(r)
        }
      }
    case "start_app", "stop_app", "runtime", "read_log", "crash_reports":
      guard let package = prompt("Bundle ID", bundle.stringValue) else { return }
      args["package"] = package
      if key.hasSuffix("_app") { args["confirm"] = true }
      call(key, args)
    default: call(key)
    }
  }
}

extension Desktop {
  func speedAction(_ key: String) {
    if key == "speed_start" { speedSettings(nil); return }
    bridge.send(["cmd": "call", "name": "speed_status", "args": JSON()]) { [self] result in
      guard key != "speed_status", let id = result["run_id"] as? String else {
        show(result)
        return
      }
      if key == "speed_set" { speedSettings(result); return }
      if key == "speed_stop" && !confirm("停止代理", "请先恢复设备原有代理设置，停止会断开连接。") { return }
      call(key, ["run_id": id])
    }
  }

  func speedSettings(_ current: JSON?) {
    let panel = NSAlert()
    panel.messageText = current == nil ? "授权并启动限速代理" : "调整网速"
    panel.informativeText = "仅限可信网络，授权当前自动测试窗口和完整 MCP / CLI，最长 15 分钟。HTTP / HTTPS 18890，SOCKS5 TCP 18891。0 kbps 不限速。退出前先恢复设备代理。"
    var rows = [("down_kbps","下载 kbps","1024"),("up_kbps","上传 kbps","256"),
                ("delay_ms","连接延迟 ms","0"),("seconds","限速秒数","120")]
    if current == nil {
      rows.insert(contentsOf:[("ip","电脑 IPv4","127.0.0.1"),("peer","设备 IPv4","127.0.0.1")],at:0)
    }
    var inputs = [String:NSTextField]()
    let view = NSView(frame:NSRect(x:0,y:0,width:340,height:rows.count*34))
    for (i,row) in rows.enumerated() {
      let y = (rows.count-i-1)*34
      let label = NSTextField(labelWithString:row.1)
      label.frame = NSRect(x:0,y:y,width:135,height:24)
      let input = NSTextField(string:(current?[row.0] as? NSNumber)?.stringValue ?? row.2)
      input.frame = NSRect(x:138,y:y,width:200,height:26)
      inputs[row.0]=input
      view.addSubview(label)
      view.addSubview(input)
    }
    panel.accessoryView=view
    panel.addButton(withTitle:tr("继续"))
    panel.addButton(withTitle:tr("取消"))
    guard panel.runModal() == .alertFirstButtonReturn else { return }
    var args = JSON()
    for (key,input) in inputs {
      let value=input.stringValue.trimmingCharacters(in:.whitespaces)
      if key=="ip" || key=="peer" { args[key]=value }
      else if let number=Int(value) { args[key]=number }
      else { show(["error":"请输入整数"]); return }
    }
    if let id=current?["run_id"] {
      args["run_id"]=id
      call("speed_set",args)
    } else {
      args["cmd"]="speed_start"
      bridge.send(args) { [self] result in show(result) }
    }
  }
}
