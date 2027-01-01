import CoreGraphics
import Foundation

// Input is one framed pair of images. No file paths or URLs are accepted.
struct Pixels {
  let width: Int
  let height: Int
  let bytes: [UInt8]

  init(_ image: CGImage) throws {
    let w = image.width
    let h = image.height
    guard w * h <= 16_000_000 else { throw ScreenError.image }
    width = w
    height = h
    var buffer = [UInt8](repeating: 0, count: w * h * 4)
    try buffer.withUnsafeMutableBytes { raw in
      guard
        let ctx = CGContext(
          data: raw.baseAddress, width: w, height: h, bitsPerComponent: 8,
          bytesPerRow: w * 4, space: CGColorSpaceCreateDeviceRGB(),
          bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue | CGBitmapInfo.byteOrder32Big.rawValue)
      else { throw ScreenError.image }
      ctx.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
    }
    bytes = buffer
  }

  func distance(_ index: Int, _ r: Int, _ g: Int, _ b: Int) -> Int {
    max(abs(Int(bytes[index]) - r), abs(Int(bytes[index + 1]) - g), abs(Int(bytes[index + 2]) - b))
  }

  func scan(_ other: Pixels?, color: Int, tolerance: Int) throws -> JSON {
    if let ref = other, ref.width != width || ref.height != height { throw ScreenError.image }
    var count = 0
    var first = -1
    for i in stride(from: 0, to: bytes.count, by: 4) {
      let hit: Bool
      if let ref = other {
        hit =
          distance(i, Int(ref.bytes[i]), Int(ref.bytes[i + 1]), Int(ref.bytes[i + 2])) > tolerance
      } else {
        hit = distance(i, color >> 16, (color >> 8) & 255, color & 255) <= tolerance
      }
      if hit {
        if first < 0 { first = i / 4 }
        count += 1
      }
    }
    var result: JSON = [
      "pixels": count, "ratio": Double(count) / Double(width * height),
      "sample": String(format: "#%02X%02X%02X", bytes[0], bytes[1], bytes[2]),
    ]
    if first >= 0 {
      result["x"] = first % width
      result["y"] = first / width
    }
    return result
  }

  // Per-channel tolerance, sparse early rejection and a full check before reporting a match.
  func locate(_ ref: Pixels, tolerance: Int) throws -> JSON {
    let w = ref.width
    let h = ref.height
    guard width >= w, height >= h else { return ["matched": false] }
    var budget = 80_000_000
    for y in 0...(height - h) {
      candidate: for x in 0...(width - w) {
        let start = (y * width + x) * 4
        for j in [0, w * h / 2, w * h - 1, w - 1, (h - 1) * w] {
          let i = j * 4
          if distance(
            start + (j / w * width + j % w) * 4, Int(ref.bytes[i]), Int(ref.bytes[i + 1]),
            Int(ref.bytes[i + 2])) > tolerance
          {
            continue candidate
          }
        }
        for row in 0..<h {
          for col in 0..<w {
            budget -= 1
            if budget < 0 { throw ScreenError.image }
            let i = (row * w + col) * 4
            if distance(
              start + (row * width + col) * 4, Int(ref.bytes[i]), Int(ref.bytes[i + 1]),
              Int(ref.bytes[i + 2])) > tolerance
            {
              continue candidate
            }
          }
        }
        return ["matched": true, "x": x, "y": y, "width": w, "height": h]
      }
    }
    return ["matched": false]
  }
}

extension Screen {
  func crop(_ rect: [Int]?) throws -> CGImage {
    guard let r = rect else { return image }
    guard r.count == 4, r[0] >= 0, r[1] >= 0, r[2] > 0, r[3] > 0, r[0] + r[2] <= image.width,
      r[1] + r[3] <= image.height,
      let cut = image.cropping(to: CGRect(x: r[0], y: r[1], width: r[2], height: r[3]))
    else { throw ScreenError.image }
    return cut
  }

  static func analyze(_ data: Data, config: String) throws -> Data {
    guard let q = try JSONSerialization.jsonObject(with: Data(config.utf8)) as? JSON,
      let n = q["length"] as? Int, n > 0, n <= data.count
    else { throw ScreenError.image }
    let frame = try Screen(data.prefix(n))
    let region = q["region"] as? [Int]
    guard region == nil || region?.count == 4 else { throw ScreenError.image }
    let x = region?[0] ?? 0
    let y = region?[1] ?? 0
    let cut = try frame.crop(region)
    if q["op"] as? String == "ocr" {
      let lines = try Screen(cg: cut).recognize().map {
        Line(
          text: $0.text, confidence: $0.confidence,
          box: [$0.box[0] + x, $0.box[1] + y, $0.box[2], $0.box[3]])
      }
      return try JSONEncoder().encode(lines)
    }
    let pixels = try Pixels(cut)
    let tolerance = q["tolerance"] as? Int ?? 0
    var result: JSON
    if n < data.count {
      let reference = try Screen(Data(data.dropFirst(n)))
      if let rect = q["template"] as? [Int] {
        result = try pixels.locate(Pixels(reference.crop(rect)), tolerance: tolerance)
      } else {
        guard frame.image.width == reference.image.width,
          frame.image.height == reference.image.height
        else { throw ScreenError.image }
        result = try pixels.scan(Pixels(reference.crop(region)), color: 0, tolerance: tolerance)
      }
    } else {
      result = try pixels.scan(nil, color: q["rgb"] as? Int ?? 0, tolerance: tolerance)
    }
    if let col = result["x"] as? Int, let row = result["y"] as? Int {
      result["x"] = col + x
      result["y"] = row + y
    }
    return try JSONSerialization.data(withJSONObject: result)
  }
  init(cg: CGImage) { image = cg }
}
