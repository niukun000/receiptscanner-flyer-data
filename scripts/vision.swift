import Foundation
import ImageIO
import Vision

struct Row: Codable {
  let text: String
  let confidence: Float
  let x, y, width, height: Double
}
for path in CommandLine.arguments.dropFirst() {
  let url = URL(fileURLWithPath: path)
  guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
    CGImageSourceGetStatus(source) == .statusComplete,
    let image = CGImageSourceCreateImageAtIndex(source, 0, nil)
  else { fatalError("Incomplete image") }
  var all = [Row]()
  for column in 0..<4 {
    for part in 0..<4 {
      try autoreleasepool {
        let w = Double(image.width)
        let h = Double(image.height)
        let rect = CGRect(
          x: (0.018 + Double(column) * 0.240) * w, y: max(0, Double(part) * h / 4 - h * 0.025),
          width: w * 0.240, height: h * 0.30
        ).integral
        let crop = image.cropping(to: rect)!
        let context = CGContext(
          data: nil, width: crop.width * 3, height: crop.height * 3,
          bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
          bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        context.interpolationQuality = .high
        context.draw(crop, in: CGRect(x: 0, y: 0, width: context.width, height: context.height))
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.recognitionLanguages = ["en-US", "fr-CA"]
        request.usesLanguageCorrection = false
        request.minimumTextHeight = 0.001
        try VNImageRequestHandler(cgImage: context.makeImage()!).perform([request])
        let rows = (request.results ?? []).compactMap { observation -> Row? in
          guard let value = observation.topCandidates(1).first else { return nil }
          let b = observation.boundingBox
          let y = (rect.minY + (1 - b.maxY) * Double(crop.height)) / h
          guard Int(y * 4) == part else { return nil }
          return Row(
            text: value.string, confidence: value.confidence, x: (max(0.001, b.minX) + Double(column)) / 4,
            y: y, width: b.width / 4, height: b.height * Double(crop.height) / h)
        }
        all += rows
      }
    }
  }
  try JSONEncoder().encode(all).write(to: url.appendingPathExtension("json"))
}
