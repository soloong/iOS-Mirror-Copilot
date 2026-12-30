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
  private let queue = DispatchQueue(label: "desktop")
  private let process = Runtime.process("service")
  private let input = Pipe(), output = Pipe()
  private var pending = false

  func start() throws {
    process.standardInput = input
    process.standardOutput = output
    try process.run()
  }

  func stop() {
    try? input.fileHandleForWriting.close()
  }

  func send(_ request: JSON, preview: Bool = false, done: @escaping (JSON) -> Void) {
    if preview && pending { return }
    if preview { pending = true }
    queue.async {
      let response: JSON
      do {
        guard self.process.isRunning else { throw ScreenError.connection }
        var data = try JSONSerialization.data(withJSONObject: request)
        data.append(10)
        try self.input.fileHandleForWriting.write(contentsOf: data)
        var reply = Data()
        while reply.last != 10 {
          let chunk = self.output.fileHandleForReading.availableData
          guard !chunk.isEmpty, reply.count < 32_000_000 else { throw ScreenError.connection }
          reply.append(chunk)
        }
        response = try JSONSerialization.jsonObject(with: reply) as? JSON ?? [:]
      } catch { response = ["error": error.localizedDescription] }
      DispatchQueue.main.async {
        if preview { self.pending = false }
        done(response)
      }
    }
  }
}

final class Preview: NSImageView {
  var gesture: ((JSON) -> Void)?
  var origin: NSPoint?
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
    origin = point(event)
    started = Date()
  }
  override func mouseUp(with event: NSEvent) {
    defer { origin = nil }
    guard let start = origin, let end = point(event), let size = image?.size else { return }
    var args: JSON = [
      "x": Int(start.x), "y": Int(start.y), "width": Int(size.width), "height": Int(size.height),
    ]
    let ms = min(5000, Int(-started.timeIntervalSinceNow * 1000))
    if hypot(start.x - end.x, start.y - end.y) > 6 {
      args["end_x"] = Int(end.x)
      args["end_y"] = Int(end.y)
      args["duration_ms"] = max(100, ms)
    } else if ms > 450 {
      args["duration_ms"] = ms
    }
    gesture?(args)
  }
}
