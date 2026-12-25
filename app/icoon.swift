// Tekent het icoon van Ultron: rode ringen, grijze streepjes en een getekende U.
// Gebruik: swift icoon.swift <maat> <bestand.png> [app]   ("app" = afgeronde hoeken met rand, voor het Dock)
import AppKit

let maat = Int(CommandLine.arguments[1])!, bestand = CommandLine.arguments[2]
let voorDock = CommandLine.arguments.count > 3
let beeld = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: maat, pixelsHigh: maat, bitsPerSample: 8, samplesPerPixel: 4,
                             hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: beeld)
let c = NSGraphicsContext.current!.cgContext
c.scaleBy(x: CGFloat(maat) / 1024, y: CGFloat(maat) / 1024)

func kleur(_ r: CGFloat, _ g: CGFloat, _ b: CGFloat, _ a: CGFloat = 1) -> CGColor { CGColor(red: r / 255, green: g / 255, blue: b / 255, alpha: a) }
let rood = kleur(255, 48, 66), grijs = kleur(141, 143, 152), wit = kleur(244, 244, 246)
let vlak = voorDock ? CGRect(x: 100, y: 100, width: 824, height: 824) : CGRect(x: 0, y: 0, width: 1024, height: 1024)
if voorDock { c.addPath(CGPath(roundedRect: vlak, cornerWidth: 186, cornerHeight: 186, transform: nil)); c.clip() }
c.drawRadialGradient(CGGradient(colorsSpace: nil, colors: [kleur(48, 20, 26), kleur(11, 11, 13)] as CFArray, locations: [0, 1])!,
                     startCenter: CGPoint(x: 512, y: 512), startRadius: 0, endCenter: CGPoint(x: 512, y: 512), endRadius: 560,
                     options: .drawsAfterEndLocation)

func boog(_ r: CGFloat, _ van: CGFloat, _ tot: CGFloat, _ k: CGColor, _ dik: CGFloat, gloed: CGFloat = 0) {
    c.saveGState()
    if gloed > 0 { c.setShadow(offset: .zero, blur: gloed * CGFloat(maat) / 1024, color: rood) }
    c.setStrokeColor(k)
    c.setLineWidth(dik)
    c.addArc(center: CGPoint(x: 512, y: 512), radius: r, startAngle: van * .pi / 180, endAngle: tot * .pi / 180, clockwise: false)
    c.strokePath()
    c.restoreGState()
}
for i in 0..<60 { boog(338, CGFloat(i) * 6, CGFloat(i) * 6 + 2, grijs, 26) }
boog(300, 20, 150, rood, 14); boog(300, 200, 330, rood, 14)
boog(236, 0, 360, rood, 30, gloed: 70)
boog(210, 0, 360, grijs, 6)
// Dezelfde hoekige U als in de letters op het scherm.
c.setStrokeColor(wit)
c.setLineWidth(40)
c.setLineJoin(.miter)
c.addLines(between: [(-86, 104), (-86, -66), (-50, -104), (50, -104), (86, -66), (86, 104)].map { CGPoint(x: 512 + $0.0, y: 512 + $0.1) })
c.strokePath()
try! beeld.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: bestand))
