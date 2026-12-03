// Apple Vision OCR for the OCR baseline (2026-12-03). No network, no model download.
// Usage: vision_ocr <image> <out.json>
// VNRecognizeTextRequest, recognitionLevel .accurate, languages en-US / fr-FR / de-DE,
// usesLanguageCorrection = false (map labels are mostly names). Images larger than 2000 px on a side are
// processed in 1536 px tiles with 256 px overlap; every observation is mapped back to full-image pixels
// (origin top-left). Duplicates from overlapping tiles are removed later in Python.
import Foundation
import Vision
import CoreGraphics
import ImageIO

let args = CommandLine.arguments
guard args.count == 3 else { print("usage: vision_ocr <image> <out.json>"); exit(2) }
let url = URL(fileURLWithPath: args[1])
guard let src = CGImageSourceCreateWithURL(url as CFURL, nil),
      let img = CGImageSourceCreateImageAtIndex(src, 0, nil) else { print("cannot read image"); exit(1) }
let W = img.width, H = img.height
let TILE = 1536, OVL = 256
var tiles: [CGRect] = []
if max(W, H) <= 2000 {
    tiles = [CGRect(x: 0, y: 0, width: W, height: H)]
} else {
    var y = 0
    while true {
        var x = 0
        let th = min(TILE, H - y)
        while true {
            let tw = min(TILE, W - x)
            tiles.append(CGRect(x: x, y: y, width: tw, height: th))
            if x + tw >= W { break }
            x += TILE - OVL
        }
        if y + th >= H { break }
        y += TILE - OVL
    }
}
var out: [[String: Any]] = []
for (ti, r) in tiles.enumerated() {
    guard let crop = img.cropping(to: r) else { continue }
    let req = VNRecognizeTextRequest()
    req.recognitionLevel = .accurate
    req.recognitionLanguages = ["en-US", "fr-FR", "de-DE"]
    req.usesLanguageCorrection = false
    let h = VNImageRequestHandler(cgImage: crop, options: [:])
    try? h.perform([req])
    for obs in (req.results ?? []) {
        guard let cand = obs.topCandidates(1).first else { continue }
        let b = obs.boundingBox  // normalized, origin bottom-left, relative to the tile
        let x1 = Double(r.minX) + Double(b.minX) * Double(r.width)
        let x2 = Double(r.minX) + Double(b.maxX) * Double(r.width)
        let y1 = Double(r.minY) + (1.0 - Double(b.maxY)) * Double(r.height)
        let y2 = Double(r.minY) + (1.0 - Double(b.minY)) * Double(r.height)
        out.append(["text": cand.string, "conf": Double(cand.confidence), "bbox": [x1, y1, x2, y2], "tile": ti])
    }
}
let res: [String: Any] = ["image": args[1], "width": W, "height": H, "tiles": tiles.count, "observations": out]
let data = try JSONSerialization.data(withJSONObject: res, options: [.prettyPrinted])
try data.write(to: URL(fileURLWithPath: args[2]))
print("\(args[1]): \(tiles.count) tiles, \(out.count) observations")
