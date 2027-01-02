import Foundation
import ImageIO
import Vision

enum ScreenError: LocalizedError {
  case image, connection
  var errorDescription: String? {
    switch self {
    case .image: return "无法读取图片，请选择有效的 PNG 或 JPEG。"
    case .connection: return "无法获取截图，请检查 WebDriverAgent 和本机 8100 端口转发。"
    }
  }
}

struct Line: Codable {
  let text: String
  let confidence: Float
  let box: [Int]
}

struct Screen {
  let image: CGImage

  init(_ data: Data) throws {
    guard let source = CGImageSourceCreateWithData(data as CFData, nil),
      let image = CGImageSourceCreateImageAtIndex(source, 0, nil)
    else { throw ScreenError.image }
    self.image = image
  }

  func recognize() throws -> [Line] {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.recognitionLanguages = ["zh-Hans", "en-US"]
    try VNImageRequestHandler(cgImage: image).perform([request])
    return (request.results ?? []).compactMap { observation in
      guard let best = observation.topCandidates(1).first else { return nil }
      let r = VNImageRectForNormalizedRect(observation.boundingBox, image.width, image.height)
        .integral
      return Line(
        text: best.string, confidence: best.confidence,
        box: [Int(r.minX), image.height - Int(r.maxY), Int(r.width), Int(r.height)])
    }
  }
}

final class LocalWDA: NSObject, URLSessionTaskDelegate {
  func urlSession(
    _ session: URLSession, task: URLSessionTask,
    willPerformHTTPRedirection response: HTTPURLResponse,
    newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void
  ) {
    completionHandler(nil)
  }

  func capture() async throws -> Screen {
    let session = URLSession(configuration: .ephemeral, delegate: self, delegateQueue: nil)
    defer { session.finishTasksAndInvalidate() }
    let offset = Int(ProcessInfo.processInfo.environment["MIRROR_TEST_PORT_OFFSET"] ?? "") ?? 0
    guard (0...56000).contains(offset) else { throw ScreenError.connection }
    let url = URL(string: "http://127.0.0.1:\(8100 + offset)/screenshot")!
    let request = URLRequest(
      url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 5)
    struct Reply: Decodable { let value: Data }
    guard let (body, response) = try? await session.data(for: request),
      (response as? HTTPURLResponse)?.statusCode == 200,
      let reply = try? JSONDecoder().decode(Reply.self, from: body)
    else { throw ScreenError.connection }
    return try Screen(reply.value)
  }
}

extension Screen {
  func export(_ mode: String) throws -> Data {
    var result: JSON = ["width": image.width, "height": image.height]
    if mode == "ocr" {
      result["lines"] = try JSONSerialization.jsonObject(with: JSONEncoder().encode(recognize()))
    } else if mode != "size" {
      let ratio = mode == "preview" ? min(1, 960.0 / Double(max(image.width, image.height))) : 1
      let width = max(1, Int(Double(image.width) * ratio))
      let height = max(1, Int(Double(image.height) * ratio))
      let png = mode == "png"
      let buffer = NSMutableData()
      guard
        let ctx = CGContext(
          data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
          space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue),
        let dest = CGImageDestinationCreateWithData(
          buffer, png ? "public.png" as CFString : "public.jpeg" as CFString, 1, nil)
      else { throw ScreenError.image }
      ctx.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
      guard let scaled = ctx.makeImage() else { throw ScreenError.image }
      CGImageDestinationAddImage(dest, scaled, nil)
      guard CGImageDestinationFinalize(dest) else { throw ScreenError.image }
      result["image_width"] = width
      result["image_height"] = height
      result["data"] = buffer.base64EncodedString()
      result["mimeType"] = png ? "image/png" : "image/jpeg"
    }
    return try JSONSerialization.data(withJSONObject: result)
  }
}
