import AppKit
let image = NSImage(size: NSSize(width:840,height:230))
image.lockFocus()
NSColor.white.setFill()
NSRect(x:0,y:0,width:840,height:230).fill()
("Mirror Copilot 2026" as NSString).draw(at:NSPoint(x:60,y:78),withAttributes:[.font:NSFont.systemFont(ofSize:64),.foregroundColor:NSColor.black])
image.unlockFocus()
let bitmap = NSBitmapImageRep(data:image.tiffRepresentation!)!
try bitmap.representation(using:.png,properties:[:])!.write(to:URL(fileURLWithPath:"build/test.png"))
