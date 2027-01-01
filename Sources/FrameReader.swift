import Foundation
import ImageIO

// One receiver per desktop. Keep draining the socket while the UI is busy.
// The decoder takes only the most recent packet, never a backlog of frames.
final class FrameReader {
  struct Packet {
    let generation: UInt32
    let sequence: UInt32
    let received: Double
    let bytes: Data
  }
  private let lock = NSLock()
  private var latest: Packet?
  private var decoding = false
  var present: ((Packet, CGImage) -> Void)?

  func run(_ channel: FileHandle) {
    let fd = channel.fileDescriptor
    while let header = readExactly(20, fd) {
      let length = header.withUnsafeBytes {
        Int($0.loadUnaligned(fromByteOffset: 8, as: UInt32.self).bigEndian)
      }
      guard length > 0, length <= 24 * 1024 * 1024, let bytes = readExactly(length, fd) else {
        return
      }
      let packet = header.withUnsafeBytes { raw in
        Packet(
          generation: raw.loadUnaligned(as: UInt32.self).bigEndian,
          sequence: raw.loadUnaligned(fromByteOffset: 4, as: UInt32.self).bigEndian,
          received: Double(
            bitPattern: raw.loadUnaligned(fromByteOffset: 12, as: UInt64.self).bigEndian),
          bytes: bytes)
      }
      lock.lock()
      latest = packet
      let schedule = !decoding
      decoding = true
      lock.unlock()
      if schedule {
        DispatchQueue.global(qos: .userInitiated).async { self.decode() }
      }
    }
  }

  private func readExactly(_ size: Int, _ fd: Int32) -> Data? {
    var data = Data(count: size)
    let ok = data.withUnsafeMutableBytes { raw -> Bool in
      var offset = 0
      while offset < size {
        let count = Darwin.read(fd, raw.baseAddress!.advanced(by: offset), size - offset)
        if count < 0 && errno == EINTR { continue }
        guard count > 0 else { return false }
        offset += count
      }
      return true
    }
    return ok ? data : nil
  }

  private func decode() {
    while true {
      lock.lock()
      guard let packet = latest else {
        decoding = false
        lock.unlock()
        return
      }
      latest = nil
      lock.unlock()
      autoreleasepool {
        guard let src = CGImageSourceCreateWithData(packet.bytes as CFData, nil),
          let image = CGImageSourceCreateImageAtIndex(
            src, 0, [kCGImageSourceShouldCacheImmediately: true] as CFDictionary)
        else { return }
        DispatchQueue.main.sync { self.present?(packet, image) }
      }
    }
  }
}
