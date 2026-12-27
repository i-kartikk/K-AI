#!/usr/bin/env swift
// Generate Kartik's AI macOS AppIcon.icns — sleek obsidian glass squircle with
// luminous cyan/violet orbital halo and crisp minimalist "K" + AI spark emblem.
// Usage: swift app/scripts/make_icon.swift [output.icns]
import AppKit
import CoreGraphics
import Foundation

let outPath = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "app/Resources/AppIcon.icns"

func color(_ hex: UInt32, alpha: CGFloat = 1.0) -> CGColor {
    CGColor(
        colorSpace: CGColorSpace(name: CGColorSpace.sRGB)!,
        components: [
            CGFloat((hex >> 16) & 0xFF) / 255.0,
            CGFloat((hex >> 8) & 0xFF) / 255.0,
            CGFloat(hex & 0xFF) / 255.0,
            alpha,
        ]
    )!
}

func drawSpark(in ctx: CGContext, center: CGPoint, radius r: CGFloat) -> CGPath {
    let p = CGMutablePath()
    let inner = r * 0.28
    p.move(to: CGPoint(x: center.x, y: center.y - r))
    p.addQuadCurve(to: CGPoint(x: center.x + r, y: center.y),
                   control: CGPoint(x: center.x + inner, y: center.y - inner))
    p.addQuadCurve(to: CGPoint(x: center.x, y: center.y + r),
                   control: CGPoint(x: center.x + inner, y: center.y + inner))
    p.addQuadCurve(to: CGPoint(x: center.x - r, y: center.y),
                   control: CGPoint(x: center.x - inner, y: center.y + inner))
    p.addQuadCurve(to: CGPoint(x: center.x, y: center.y - r),
                   control: CGPoint(x: center.x - inner, y: center.y - inner))
    p.closeSubpath()
    return p
}

func drawIcon(size px: Int) -> NSBitmapImageRep {
    let s = CGFloat(px)
    let rep = NSBitmapImageRep(
        bitmapDataPlanes: nil,
        pixelsWide: px,
        pixelsHigh: px,
        bitsPerSample: 8,
        samplesPerPixel: 4,
        hasAlpha: true,
        isPlanar: false,
        colorSpaceName: .deviceRGB,
        bytesPerRow: 0,
        bitsPerPixel: 0
    )!
    rep.size = NSSize(width: s, height: s)

    NSGraphicsContext.saveGraphicsState()
    let ctx = NSGraphicsContext(bitmapImageRep: rep)!.cgContext
    let cs = CGColorSpace(name: CGColorSpace.sRGB)!

    // Top-left origin for crisp symmetric geometry.
    ctx.translateBy(x: 0, y: s)
    ctx.scaleBy(x: 1, y: -1)

    // macOS Big Sur+ squircle inset.
    let inset = s * (100.0 / 1024.0)
    let box = CGRect(x: inset, y: inset, width: s - 2 * inset, height: s - 2 * inset)
    let radius = box.width * 0.225
    let squircle = CGPath(roundedRect: box, cornerWidth: radius, cornerHeight: radius, transform: nil)

    // Outer elevation shadow.
    ctx.saveGState()
    ctx.setShadow(offset: CGSize(width: 0, height: -s * 0.018), blur: s * 0.036, color: color(0x000000, alpha: 0.40))
    ctx.addPath(squircle)
    ctx.setFillColor(color(0x070914))
    ctx.fillPath()
    ctx.restoreGState()

    // Clip to squircle.
    ctx.saveGState()
    ctx.addPath(squircle)
    ctx.clip()

    // Deep obsidian-to-indigo gradient.
    let bgGrad = CGGradient(
        colorsSpace: cs,
        colors: [color(0x11182E), color(0x0B0F21), color(0x060812)] as CFArray,
        locations: [0.0, 0.52, 1.0]
    )!
    ctx.drawLinearGradient(
        bgGrad,
        start: CGPoint(x: box.minX, y: box.minY),
        end: CGPoint(x: box.maxX, y: box.maxY),
        options: []
    )

    // Ambient dual aurora glow (violet top-left, electric cyan bottom-right).
    let violetGlow = CGGradient(
        colorsSpace: cs,
        colors: [color(0x8B5CF6, alpha: 0.45), color(0x6366F1, alpha: 0.14), color(0x6366F1, alpha: 0.0)] as CFArray,
        locations: [0.0, 0.45, 1.0]
    )!
    ctx.drawRadialGradient(
        violetGlow,
        startCenter: CGPoint(x: box.midX - box.width * 0.18, y: box.midY - box.height * 0.18),
        startRadius: 0,
        endCenter: CGPoint(x: box.midX - box.width * 0.18, y: box.midY - box.height * 0.18),
        endRadius: box.width * 0.62,
        options: []
    )

    let cyanGlow = CGGradient(
        colorsSpace: cs,
        colors: [color(0x22D3EE, alpha: 0.42), color(0x0EA5E9, alpha: 0.12), color(0x0EA5E9, alpha: 0.0)] as CFArray,
        locations: [0.0, 0.45, 1.0]
    )!
    ctx.drawRadialGradient(
        cyanGlow,
        startCenter: CGPoint(x: box.midX + box.width * 0.20, y: box.midY + box.height * 0.18),
        startRadius: 0,
        endCenter: CGPoint(x: box.midX + box.width * 0.20, y: box.midY + box.height * 0.18),
        endRadius: box.width * 0.56,
        options: []
    )

    // Subtle concentric AI glass rings.
    let center = CGPoint(x: box.midX, y: box.midY)
    let outerRingR = box.width * 0.34
    ctx.saveGState()
    ctx.addEllipse(in: CGRect(x: center.x - outerRingR, y: center.y - outerRingR, width: outerRingR * 2, height: outerRingR * 2))
    ctx.setStrokeColor(color(0xE0F2FE, alpha: 0.16))
    ctx.setLineWidth(max(1.0, s * 0.008))
    ctx.strokePath()
    ctx.restoreGState()

    // Gradient luminous orbital arc.
    ctx.saveGState()
    let arcPath = CGMutablePath()
    arcPath.addArc(center: center, radius: outerRingR, startAngle: -.pi * 0.85, endAngle: .pi * 0.15, clockwise: false)
    let strokedArc = arcPath.copy(strokingWithWidth: max(2.0, s * 0.022), lineCap: .round, lineJoin: .round, miterLimit: 4)
    ctx.addPath(strokedArc)
    ctx.clip()
    let arcGrad = CGGradient(
        colorsSpace: cs,
        colors: [color(0x22D3EE), color(0x818CF8), color(0xC084FC)] as CFArray,
        locations: [0.0, 0.5, 1.0]
    )!
    ctx.drawLinearGradient(
        arcGrad,
        start: CGPoint(x: center.x - outerRingR, y: center.y - outerRingR),
        end: CGPoint(x: center.x + outerRingR, y: center.y + outerRingR),
        options: []
    )
    ctx.restoreGState()

    // Stylized geometric "K" monogram with gradient fill.
    ctx.saveGState()
    ctx.setShadow(offset: CGSize(width: 0, height: s * 0.012), blur: s * 0.032, color: color(0x22D3EE, alpha: 0.35))
    let strokeW = max(2.0, box.width * 0.072)
    let kh = box.height * 0.34
    let kx = center.x - box.width * 0.12
    let kyTop = center.y - kh * 0.5
    let kyBot = center.y + kh * 0.5

    let kPath = CGMutablePath()
    // Vertical stem
    kPath.move(to: CGPoint(x: kx, y: kyTop))
    kPath.addLine(to: CGPoint(x: kx, y: kyBot))
    // Upper arm
    kPath.move(to: CGPoint(x: kx + box.width * 0.24, y: kyTop))
    kPath.addLine(to: CGPoint(x: kx + box.width * 0.02, y: center.y))
    // Lower arm
    kPath.move(to: CGPoint(x: kx + box.width * 0.07, y: center.y - box.height * 0.02))
    kPath.addLine(to: CGPoint(x: kx + box.width * 0.25, y: kyBot))

    let strokedK = kPath.copy(strokingWithWidth: strokeW, lineCap: .round, lineJoin: .round, miterLimit: 4)
    ctx.addPath(strokedK)
    ctx.clip()
    let kGrad = CGGradient(
        colorsSpace: cs,
        colors: [color(0xFFFFFF), color(0xE0F2FE), color(0xC4B5FD)] as CFArray,
        locations: [0.0, 0.55, 1.0]
    )!
    ctx.drawLinearGradient(
        kGrad,
        start: CGPoint(x: kx, y: kyTop),
        end: CGPoint(x: kx + box.width * 0.26, y: kyBot),
        options: []
    )
    ctx.restoreGState()

    // Signature 4-point AI spark floating at top-right of the K.
    ctx.saveGState()
    let sparkCenter = CGPoint(x: center.x + box.width * 0.23, y: center.y - box.height * 0.22)
    let sparkR = box.width * 0.095
    let spark = drawSpark(in: ctx, center: sparkCenter, radius: sparkR)
    ctx.setShadow(offset: .zero, blur: s * 0.028, color: color(0x67E8F9, alpha: 0.90))
    ctx.addPath(spark)
    ctx.setFillColor(color(0xFFFFFF))
    ctx.fillPath()
    ctx.restoreGState()

    // Crisp inner glass rim.
    ctx.addPath(squircle)
    ctx.setStrokeColor(color(0xFFFFFF, alpha: 0.16))
    ctx.setLineWidth(max(1.0, s * 0.008))
    ctx.strokePath()

    ctx.restoreGState() // end squircle clip
    NSGraphicsContext.restoreGraphicsState()
    return rep
}

let iconsetURL = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("KartiksAI.iconset")
try? FileManager.default.removeItem(at: iconsetURL)
try FileManager.default.createDirectory(at: iconsetURL, withIntermediateDirectories: true)

let specs: [(String, Int)] = [
    ("icon_16x16.png", 16), ("icon_16x16@2x.png", 32),
    ("icon_32x32.png", 32), ("icon_32x32@2x.png", 64),
    ("icon_128x128.png", 128), ("icon_128x128@2x.png", 256),
    ("icon_256x256.png", 256), ("icon_256x256@2x.png", 512),
    ("icon_512x512.png", 512), ("icon_512x512@2x.png", 1024),
]

for (name, px) in specs {
    let rep = drawIcon(size: px)
    guard let data = rep.representation(using: .png, properties: [:]) else {
        fatalError("Could not encode \(name)")
    }
    try data.write(to: iconsetURL.appendingPathComponent(name))
}

let proc = Process()
proc.executableURL = URL(fileURLWithPath: "/usr/bin/iconutil")
proc.arguments = ["-c", "icns", iconsetURL.path, "-o", outPath]
try proc.run()
proc.waitUntilExit()
if proc.terminationStatus != 0 {
    fatalError("iconutil failed with status \(proc.terminationStatus)")
}
try? FileManager.default.removeItem(at: iconsetURL)
print("Generated \(outPath)")
