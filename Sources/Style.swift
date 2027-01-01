import AppKit

extension NSColor {
  convenience init(rgb: Int, alpha: CGFloat = 1) {
    self.init(
      srgbRed: CGFloat(rgb >> 16) / 255, green: CGFloat((rgb >> 8) & 255) / 255,
      blue: CGFloat(rgb & 255) / 255, alpha: alpha)
  }
  static let ink = NSColor(rgb: 0x19243A)
  static let muted = NSColor(rgb: 0x63718A)
  static let accent = NSColor(rgb: 0x5155DE)
  static let line = NSColor(rgb: 0xE2E7F0)
}

func label(
  _ string: String, _ size: CGFloat = 13, _ weight: NSFont.Weight = .regular,
  _ color: NSColor = .ink
) -> NSTextField {
  let view = NSTextField(labelWithString: tr(string))
  view.font = .systemFont(ofSize: size, weight: weight)
  view.textColor = color
  return view
}

func symbol(_ name: String, _ size: CGFloat, _ color: NSColor) -> NSImageView {
  let view = NSImageView()
  view.image = NSImage(systemSymbolName: name, accessibilityDescription: nil)
  view.symbolConfiguration = .init(pointSize: size, weight: .medium)
  view.contentTintColor = color
  return view
}

func stack(_ views: [NSView], _ gap: CGFloat = 10, vertical: Bool = false) -> NSStackView {
  let row = NSStackView(views: views)
  row.spacing = gap
  row.orientation = vertical ? .vertical : .horizontal
  row.alignment = vertical ? .leading : .centerY
  return row
}

func spacer() -> NSView {
  let view = NSView()
  view.setContentHuggingPriority(.init(1), for: .horizontal)
  return view
}

func line() -> NSView {
  let view = NSView()
  view.wantsLayer = true
  view.layer?.backgroundColor = NSColor.line.cgColor
  view.heightAnchor.constraint(equalToConstant: 1).isActive = true
  return view
}

final class Action: NSButton {
  var primary = false { didSet { needsDisplay = true } }
  var hover = false
  var track: NSTrackingArea?
  init(_ text: String, icon: String = "", primary: Bool = false) {
    super.init(frame: .zero)
    self.primary = primary
    title = tr(text)
    isBordered = false
    font = .systemFont(ofSize: 13, weight: .medium)
    if !icon.isEmpty {
      image = NSImage(systemSymbolName: icon, accessibilityDescription: nil)
      imagePosition = text.isEmpty ? .imageOnly : .imageLeading
    }
    heightAnchor.constraint(equalToConstant: 34).isActive = true
    setContentHuggingPriority(.required, for: .horizontal)
  }
  required init?(coder: NSCoder) { fatalError() }
  override var intrinsicContentSize: NSSize {
    NSSize(width: super.intrinsicContentSize.width + (title.isEmpty ? 16 : 24), height: 34)
  }
  override func updateTrackingAreas() {
    super.updateTrackingAreas()
    if let track { removeTrackingArea(track) }
    let area = NSTrackingArea(
      rect: .zero, options: [.mouseEnteredAndExited, .activeInKeyWindow, .inVisibleRect],
      owner: self)
    addTrackingArea(area)
    track = area
  }
  override func mouseEntered(with event: NSEvent) {
    hover = true
    needsDisplay = true
  }
  override func mouseExited(with event: NSEvent) {
    hover = false
    needsDisplay = true
  }
  override func draw(_ dirtyRect: NSRect) {
    let focused = (hover || isHighlighted) && isEnabled
    let bg = primary ? (focused ? 0x4142BF : 0x5155DE) : (focused ? 0xE4E8F6 : 0xF1F3F9)
    let path = NSBezierPath(roundedRect: bounds, xRadius: 9, yRadius: 9)
    NSColor(rgb: bg, alpha: isEnabled ? 1 : 0.55).setFill()
    path.fill()
    let ink: NSColor = isEnabled ? (primary ? .white : .ink) : .muted
    let width = bounds.width - 10
    let showIcon =
      image != nil
      && (title.isEmpty
        || (title as NSString).size(withAttributes: [.font: font!]).width + 22 <= width)
    let offset: CGFloat = !showIcon ? 0 : (title.isEmpty ? 16 : 22)
    var size: CGFloat = 13
    while size > 10
      && (title as NSString).size(withAttributes: [
        .font: NSFont.systemFont(ofSize: size, weight: .medium)
      ]).width + offset > width
    { size -= 1 }
    let text = NSAttributedString(
      string: title,
      attributes: [.font: NSFont.systemFont(ofSize: size, weight: .medium), .foregroundColor: ink])
    let start = round((bounds.width - text.size().width - offset) / 2)
    if showIcon, let icon = image?.copy() as? NSImage {
      let rect = NSRect(x: start, y: bounds.midY - 8, width: 16, height: 16)
      icon.lockFocus()
      ink.setFill()
      NSRect(origin: .zero, size: icon.size).fill(using: .sourceAtop)
      icon.unlockFocus()
      icon.draw(in: rect)
    }
    text.draw(at: NSPoint(x: start + offset, y: round(bounds.midY - text.size().height / 2)))
  }
}

// Draw in logical points so the empty state scales cleanly on Retina displays.
final class Stage: NSView {
  var empty = true { didSet { if empty != oldValue { needsDisplay = true } } }
  override func draw(_ dirtyRect: NSRect) {
    NSBezierPath(roundedRect: bounds, xRadius: 18, yRadius: 18).addClip()
    NSColor(rgb: 0x11162A).setFill()
    bounds.fill()
    if !empty { return }
    NSGradient(starting: NSColor(rgb: 0x31386D), ending: NSColor(rgb: 0x10152A))?
      .draw(in: bounds, relativeCenterPosition: NSPoint(x: 0, y: 0.28))
    let mid = NSPoint(x: bounds.midX, y: bounds.midY + 58)
    NSColor.white.withAlphaComponent(0.07).setFill()
    for x in stride(from: 12, to: Int(bounds.width), by: 24) {
      for y in stride(from: 12, to: Int(bounds.height), by: 24) {
        NSBezierPath(ovalIn: NSRect(x: x, y: y, width: 1, height: 1)).fill()
      }
    }
    NSGraphicsContext.saveGraphicsState()
    let transform = NSAffineTransform()
    transform.translateX(by: mid.x, yBy: mid.y)
    transform.scale(by: min(1, bounds.height / 530))
    transform.concat()
    for r: CGFloat in [119, 149, 182] {
      let circle = NSBezierPath(ovalIn: NSRect(x: -r, y: -r, width: 2 * r, height: 2 * r))
      NSColor(rgb: 0x9CA9FF, alpha: 0.13).setStroke()
      circle.stroke()
    }
    func glass(_ rect: NSRect, _ radius: CGFloat, _ a: Int, _ b: Int) {
      let path = NSBezierPath(roundedRect: rect, xRadius: radius, yRadius: radius)
      NSGradient(starting: NSColor(rgb: a), ending: NSColor(rgb: b))?.draw(in: path, angle: 50)
      NSColor.white.withAlphaComponent(0.57).setStroke()
      path.lineWidth = 1.4
      path.stroke()
    }
    glass(NSRect(x: -114, y: -64, width: 202, height: 142), 13, 0x383990, 0x7EB7F3)
    glass(NSRect(x: -108, y: -58, width: 190, height: 130), 9, 0x202A5C, 0x5968DB)
    for (y, c) in [(18, 0x778CFF), (0, 0x6384E8), (-19, 0x54C1ED)] {
      let wave = NSBezierPath()
      wave.move(to: NSPoint(x: -107, y: y - 21))
      wave.curve(
        to: NSPoint(x: 81, y: y + 6), controlPoint1: NSPoint(x: -43, y: y - 21),
        controlPoint2: NSPoint(x: -27, y: y + 56))
      wave.lineWidth = 8
      NSColor(rgb: c, alpha: 0.64).setStroke()
      wave.stroke()
    }
    glass(NSRect(x: 18, y: -89, width: 91, height: 179), 19, 0x292E66, 0xC2CBFF)
    glass(NSRect(x: 23, y: -84, width: 81, height: 169), 15, 0x9B7AF2, 0x515AE5)
    let screen = NSBezierPath(
      roundedRect: NSRect(x: 23, y: -84, width: 81, height: 169), xRadius: 15, yRadius: 15)
    screen.addClip()
    for (x, y, c) in [(-68, -80, 0x66D9ED), (-34, -119, 0x5367D8), (56, -88, 0x3D45B1)] {
      NSColor(rgb: c, alpha: 0.76).setFill()
      NSBezierPath(ovalIn: NSRect(x: x, y: y, width: 154, height: 132)).fill()
    }
    NSColor.ink.setFill()
    NSBezierPath(roundedRect: NSRect(x: 49, y: 73, width: 29, height: 7), xRadius: 4, yRadius: 4)
      .fill()
    NSColor.white.setFill()
    NSBezierPath(roundedRect: NSRect(x: 47, y: -79, width: 34, height: 3), xRadius: 2, yRadius: 2)
      .fill()
    NSGraphicsContext.restoreGraphicsState()
    let baseline = mid.y - min(155, bounds.height * 0.29)
    for (text, y, size, color) in [
      ("连接 iPhone 或 iPad", baseline, 23.0, NSColor.white),
      ("使用 USB 连接设备，或选择本机 WDA 服务", baseline - 31, 14.0, NSColor(rgb: 0xB0BCDF)),
    ] {
      let s = NSAttributedString(
        string: tr(text),
        attributes: [
          .font: NSFont.systemFont(ofSize: size, weight: size > 16 ? .semibold : .regular),
          .foregroundColor: color,
        ])
      s.draw(at: NSPoint(x: bounds.midX - s.size().width / 2, y: y))
    }
  }
}
