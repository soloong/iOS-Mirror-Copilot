import AppKit

typealias JSON = [String: Any]

enum Runtime {
  static let executable = URL(fileURLWithPath: CommandLine.arguments[0]).standardizedFileURL
    .resolvingSymlinksInPath()
  static let resources = executable.deletingLastPathComponent().deletingLastPathComponent()
    .appendingPathComponent("Resources")
  static func process(_ script: String, _ arguments: [String] = []) -> Process {
    let task = Process()
    task.executableURL = resources.appendingPathComponent("python/bin/python3")
    task.arguments =
      ["-E", "-s", "-B", resources.appendingPathComponent("Service/" + script + ".py").path]
      + arguments
    var env = ProcessInfo.processInfo.environment
    env["IOS_READER"] = executable.path
    task.environment = env
    return task
  }
}

// Serialize only desktop requests. A pending preview never queues another preview.
final class Bridge {
  private let queue = DispatchQueue(label: "desktop", qos: .userInitiated)
  let id = ProcessInfo.processInfo.environment["MIRROR_WINDOW"] ?? "main"
  private lazy var process = Runtime.process("service", [id, "--push"])
  private var channel: FileHandle?
  let frames = FrameReader()
  private let output = Pipe()
  private var pending = false
  private var pendingInputs = 0

  func start() throws {
    var pair: [Int32] = [-1, -1]
    guard socketpair(AF_UNIX, SOCK_STREAM, 0, &pair) == 0 else { throw ScreenError.connection }
    let host = FileHandle(fileDescriptor: pair[0], closeOnDealloc: true)
    let child = FileHandle(fileDescriptor: pair[1], closeOnDealloc: true)
    var on: Int32 = 1
    setsockopt(pair[0], SOL_SOCKET, SO_NOSIGPIPE, &on, socklen_t(MemoryLayout.size(ofValue: on)))
    channel = host
    process.standardInput = child
    process.standardOutput = output
    try process.run()
    try child.close()
    DispatchQueue.global(qos: .userInitiated).async { [frames] in frames.run(host) }
  }

  func stop() {
    if let channel { shutdown(channel.fileDescriptor, SHUT_RDWR) }
  }

  func send(_ request: JSON, preview: Bool = false, done: @escaping (JSON) -> Void) {
    // Video is pushed independently. Skip status polls while a gesture is in flight.
    if preview && (pending || pendingInputs > 0) { return }
    let input = request["cmd"] as? String == "input"
    if input { pendingInputs += 1 }
    if preview { pending = true }
    queue.async {
      let response: JSON
      do {
        guard self.process.isRunning, let channel = self.channel else {
          throw ScreenError.connection
        }
        var data = try JSONSerialization.data(withJSONObject: request)
        data.append(10)
        try channel.write(contentsOf: data)
        var reply = Data()
        while reply.last != 10 {
          let chunk = self.output.fileHandleForReading.availableData
          guard !chunk.isEmpty, reply.count < 32_000_000 else { throw ScreenError.connection }
          reply.append(chunk)
        }
        response = try JSONSerialization.jsonObject(with: reply) as? JSON ?? [:]
      } catch { response = ["error": error.localizedDescription] }
      DispatchQueue.main.async {
        if input { self.pendingInputs -= 1 }
        if preview { self.pending = false }
        done(response)
      }
    }
  }
}

final class Preview: NSImageView {
  // The stage sizes the preview. Keep frame pixels solely for rendering and hit testing.
  override var intrinsicContentSize: NSSize {
    NSSize(width: NSView.noIntrinsicMetric, height: NSView.noIntrinsicMetric)
  }

  var gesture: ((JSON) -> Void)?
  var cancelSelection: (() -> Void)?
  var selecting = false {
    didSet {
      origin = nil
      dragRect = nil
      window?.invalidateCursorRects(for: self)
    }
  }
  override var acceptsFirstResponder: Bool { selecting }
  override func cancelOperation(_ sender: Any?) { if selecting { cancelSelection?() } }
  override func resetCursorRects() {
    super.resetCursorRects()
    if selecting { addCursorRect(bounds, cursor: .crosshair) }
  }
  private var dragRect: [Int]? { didSet { needsDisplay = true } }
  override func mouseDragged(with event: NSEvent) {
    guard selecting, let a = origin, let b = point(event) else { return }
    dragRect = [
      Int(min(a.x, b.x)), Int(min(a.y, b.y)), Int(abs(a.x - b.x)) + 1, Int(abs(a.y - b.y)) + 1,
    ]
  }
  var selection: [Int]? { didSet { needsDisplay = true } }
  override func draw(_ dirtyRect: NSRect) {
    super.draw(dirtyRect)
    guard let r = dragRect ?? selection, let size = image?.size else { return }
    let scale = min(bounds.width / size.width, bounds.height / size.height)
    let x = bounds.midX + (CGFloat(r[0]) - size.width / 2) * scale
    let top = CGFloat(r[1]) - size.height / 2
    let y = bounds.midY + (isFlipped ? top : -top - CGFloat(r[3])) * scale
    let rect = NSRect(x: x, y: y, width: CGFloat(r[2]) * scale, height: CGFloat(r[3]) * scale)
    NSColor.systemTeal.setStroke()
    let border = NSBezierPath(rect: rect)
    border.lineWidth = 2
    border.stroke()
  }
  var origin: NSPoint?
  private var originalSize: NSSize?
  var started = Date()
  private func point(_ event: NSEvent) -> NSPoint? {
    guard let image else { return nil }
    let p = convert(event.locationInWindow, from: nil)
    let scale = min(bounds.width / image.size.width, bounds.height / image.size.height)
    let x = (p.x - bounds.midX) / scale + image.size.width / 2
    let y = (isFlipped ? 1.0 : -1.0) * (p.y - bounds.midY) / scale + image.size.height / 2
    if x < 0 || x >= image.size.width || y < 0 || y >= image.size.height { return nil }
    return NSPoint(x: x, y: y)
  }
  override func mouseDown(with event: NSEvent) {
    originalSize = image?.size
    origin = point(event)
    started = Date()
  }
  override func mouseUp(with event: NSEvent) {
    defer {
      origin = nil
      dragRect = nil
    }
    guard let start = origin, let end = point(event), let size = image?.size,
      size == originalSize else { return }
    var args: JSON = [
      "x": Int(start.x), "y": Int(start.y), "width": Int(size.width), "height": Int(size.height),
    ]
    let ms = min(5000, Int(-started.timeIntervalSinceNow * 1000))
    if hypot(start.x - end.x, start.y - end.y) > (selecting ? 0 : 6) {
      args["end_x"] = Int(end.x)
      args["end_y"] = Int(end.y)
      args["duration_ms"] = max(100, ms)
    } else if ms > 450 {
      args["duration_ms"] = ms
    }
    gesture?(args)
  }
}
