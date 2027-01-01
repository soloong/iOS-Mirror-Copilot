import AppKit
import ImageIO

// Local fixture only. Compare the center label in consecutive decoded images,
// excluding the animated button. Times stop before display compositing.
@main final class LatencyTest {
  let bridge = Bridge()
  var signature: [UInt8] = []
  var started = 0.0
  var ready = false
  var elapsed = [Int]()
  var last = 0
  var timer: Timer?
  var width = 0, height = 0

  static func main() throws {
    if CommandLine.arguments.count == 3 && CommandLine.arguments[1] == "frame" {
      let data = try Screen(FileHandle.standardInput.readDataToEndOfFile()).export(
        CommandLine.arguments[2])
      FileHandle.standardOutput.write(data)
      return
    }
    setbuf(stdout, nil)
    let test = LatencyTest()
    try test.start()
    RunLoop.main.run()
  }

  func start() throws {
    guard ProcessInfo.processInfo.environment["MIRROR_TEST_PORT_OFFSET"] == "20000" else {
      fatalError("Use the dedicated test WDA")
    }
    #if !LEGACY
      bridge.frames.present = { packet, frame in
        precondition(packet.generation == 1)
        self.frame(frame)
      }
    #endif
    try bridge.start()
    bridge.send(["cmd": "connect", "serial": "localhost", "generation": 1]) { result in
      precondition(result["error"] == nil, "\(result)")
      #if LEGACY
        self.timer = Timer.scheduledTimer(withTimeInterval: 0.08, repeats: true) { _ in
          self.bridge.send(["cmd": "frame", "last": self.last], preview: true) { r in
            if let data = r["image"] as? String, let bytes = Data(base64Encoded: data),
              let image = NSBitmapImageRep(data: bytes)?.cgImage
            {
              self.last = r["seq"] as! Int
              self.frame(image)
            }
          }
        }
      #endif
      DispatchQueue.main.asyncAfter(deadline: .now() + 1) { self.verify() }
    }
    DispatchQueue.main.asyncAfter(deadline: .now() + 70) { fatalError("No visual response") }
  }

  func verify() {
    bridge.send(["cmd": "call", "name": "ui_state", "args": ["contains": "Run test"]]) { r in
      precondition(!(r["nodes"] as! [JSON]).isEmpty && self.width > 0)
      print("Frame", self.width, self.height)
      self.tap()
    }
  }

  func tap() {
    started = ProcessInfo.processInfo.systemUptime
    ready = false
    bridge.send([
      "cmd": "input", "name": "tap",
      "args": ["x": width / 2, "y": height / 2, "width": width, "height": height],
    ]) { r in
      precondition(r["sent"] as? Bool == true, "\(r)")
      self.ready = true
      self.next()
    }
  }

  func frame(_ image: CGImage) {
    width = image.width
    height = image.height
    let label = CGRect(
      x: Double(width) * 0.3, y: Double(height) * 0.37, width: Double(width) * 0.4,
      height: Double(height) * 0.055)
    let crop = image.cropping(to: label)!
    var pixels = [UInt8](repeating: 0, count: 100 * 32)
    pixels.withUnsafeMutableBytes { buf in
      let ctx = CGContext(
        data: buf.baseAddress, width: 100, height: 32, bitsPerComponent: 8, bytesPerRow: 100,
        space: CGColorSpaceCreateDeviceGray(), bitmapInfo: 0)!
      ctx.draw(crop, in: CGRect(x: 0, y: 0, width: 100, height: 32))
    }
    if started > 0 && zip(pixels, signature).filter({ abs(Int($0) - Int($1)) > 35 }).count > 40 {
      elapsed.append(Int((ProcessInfo.processInfo.systemUptime - started) * 1000))
      print("Change ms", elapsed.last!)
      started = 0
      next()
    }
    signature = pixels
  }

  func next() {
    guard ready && started == 0 else { return }
    if elapsed.count < 11 {
      DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) { self.tap() }
    } else {
      timer?.invalidate()
      print("Warm median", Double(elapsed.dropFirst().sorted()[4...5].reduce(0, +)) / 2)
      bridge.send(["cmd": "disconnect"]) { _ in
        self.bridge.stop()
        exit(0)
      }
    }
  }
}
