import Foundation

// Plain numeric commands can use the running desktop service directly.
// All flags and other forms still use the full CLI parser. Service.call validates both.
func directGesture(_ args: [String]) -> JSON? {
  guard let name = args.first, name == "tap" || name == "swipe" else { return nil }
  let keys = name == "tap" ? ["x", "y"] : ["x", "y", "end_x", "end_y"]
  let points = args.dropFirst().compactMap { Int($0) }
  guard points.count == keys.count, args.count == keys.count + 1 else { return nil }
  return ["name": name, "args": Dictionary(uniqueKeysWithValues: zip(keys, points))]
}

func sendGesture(_ request: JSON) throws -> JSON {
  let home = ProcessInfo.processInfo.environment["HOME"] ?? NSHomeDirectory()
  let path = (home + "/Library/Application Support/iOSMirrorCopilot/main.sock").utf8CString
  var address = sockaddr_un()
  address.sun_family = sa_family_t(AF_UNIX)
  guard path.count <= MemoryLayout.size(ofValue: address.sun_path) else {
    throw ScreenError.connection
  }
  withUnsafeMutableBytes(of: &address.sun_path) { $0.copyBytes(from: path.map { UInt8(bitPattern: $0) }) }
  let fd = socket(AF_UNIX, SOCK_STREAM, 0)
  guard fd >= 0 else { throw ScreenError.connection }
  let channel = FileHandle(fileDescriptor: fd, closeOnDealloc: true)
  defer { try? channel.close() }
  var on: Int32 = 1
  var timeout = timeval(tv_sec: 45, tv_usec: 0)
  setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &on, socklen_t(MemoryLayout.size(ofValue: on)))
  setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, socklen_t(MemoryLayout.size(ofValue: timeout)))
  let result = withUnsafePointer(to: &address) {
    $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
      connect(fd, $0, socklen_t(MemoryLayout<sockaddr_un>.size))
    }
  }
  guard result == 0 else { return ["error": "Start Mirror Copilot for iOS first"] }
  // Do not retry via Python on failure: the service may already have sent the touch.
  try channel.write(contentsOf: JSONSerialization.data(withJSONObject: request) + Data([10]))
  var data = Data()
  while data.last != 10 {
    var bytes = [UInt8](repeating: 0, count: 4096)
    let count = recv(fd, &bytes, bytes.count, 0)
    guard count > 0, data.count < 65536 else { throw ScreenError.connection }
    data.append(contentsOf: bytes.prefix(count))
  }
  guard let response = try JSONSerialization.jsonObject(with: data) as? JSON else {
    throw ScreenError.connection
  }
  return response
}
