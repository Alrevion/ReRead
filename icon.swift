// swift icon.swift <out.png>   the ReRead icon: a page with one old line struck out and the new one marked
import AppKit

let size = 1024
let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: size, pixelsHigh: size, bitsPerSample: 8,
                           samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
                           bytesPerRow: 0, bitsPerPixel: 0)!
NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)

func color(_ hex: Int) -> NSColor {
    NSColor(srgbRed: CGFloat(hex >> 16 & 255) / 255, green: CGFloat(hex >> 8 & 255) / 255, blue: CGFloat(hex & 255) / 255, alpha: 1)
}
func box(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat, _ r: CGFloat) -> NSBezierPath {
    NSBezierPath(roundedRect: NSRect(x: x, y: y, width: w, height: h), xRadius: r, yRadius: r)
}
func fill(_ path: NSBezierPath, _ hex: Int) { color(hex).setFill(); path.fill() }
func shadowed(_ blur: CGFloat, _ draw: () -> Void) {
    NSGraphicsContext.saveGraphicsState()
    let s = NSShadow()
    s.shadowColor = NSColor.black.withAlphaComponent(0.35)
    s.shadowBlurRadius = blur
    s.shadowOffset = NSSize(width: 0, height: -blur / 2)
    s.set()
    draw()
    NSGraphicsContext.restoreGraphicsState()
}

let tile = box(100, 100, 824, 824, 186)
shadowed(28) { fill(tile, 0x0B0D10) }
NSGradient(starting: color(0x23272E), ending: color(0x07090B))!.draw(in: tile, angle: -90)

shadowed(40) { fill(box(262, 214, 440, 580, 34), 0xF7F8F9) }
fill(box(320, 696, 230, 40, 20), 0x15181D)        // title
fill(box(320, 618, 324, 24, 12), 0xC9CDD3)
fill(box(320, 566, 280, 24, 12), 0xC9CDD3)
fill(box(320, 486, 250, 24, 12), 0xF2A9A2)        // old line
fill(box(304, 495, 282, 8, 4), 0xE0483B)          // struck out
fill(box(300, 400, 364, 62, 16), 0xC6F432)        // new line
fill(box(320, 419, 300, 24, 12), 0x33400A)
fill(box(320, 336, 324, 24, 12), 0xC9CDD3)
fill(box(320, 284, 190, 24, 12), 0xC9CDD3)

let badge = NSBezierPath(ovalIn: NSRect(x: 588, y: 176, width: 236, height: 236))
shadowed(30) { fill(badge, 0xC6F432) }
let tick = NSBezierPath()
tick.move(to: NSPoint(x: 648, y: 294))
tick.line(to: NSPoint(x: 690, y: 252))
tick.line(to: NSPoint(x: 766, y: 340))
tick.lineWidth = 34
tick.lineCapStyle = .round
tick.lineJoinStyle = .round
color(0x0B0D10).setStroke()
tick.stroke()

try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
