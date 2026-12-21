import Foundation
import ImageIO
import Vision

struct Row: Codable {
  var text: String
  let confidence: Float
  let x, y, width, height: Double
}

func read(_ image: CGImage, _ rect: CGRect, pad: Double, scale: Int) throws -> String? {
  guard let crop = image.cropping(to: rect.insetBy(dx: -pad, dy: -pad).integral),
    let ctx = CGContext(
      data: nil, width: crop.width * scale, height: crop.height * scale,
      bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
      bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)
  else { return nil }
  ctx.draw(crop, in: CGRect(x: 0, y: 0, width: ctx.width, height: ctx.height))
  let req = VNRecognizeTextRequest()
  req.usesLanguageCorrection = false
  try VNImageRequestHandler(cgImage: ctx.makeImage()!).perform([req])
  guard req.results?.count == 1, let result = req.results?.first?.topCandidates(1).first,
    result.confidence >= 0.8
  else { return nil }
  return result.string
}

for path in CommandLine.arguments.dropFirst() {
  let url = URL(fileURLWithPath: path)
  let output = url.appendingPathExtension("json")
  var rows = try JSONDecoder().decode([Row].self, from: Data(contentsOf: output))
  let image = CGImageSourceCreateImageAtIndex(
    CGImageSourceCreateWithURL(url as CFURL, nil)!, 0, nil)!
  let w = Double(image.width)
  let h = Double(image.height)
  for (i, r) in rows.enumerated()
  where r.text.range(of: #"^\$[A-Za-z][0-9]{2}$"#, options: .regularExpression) != nil {
    // Reverse the column transform from vision.swift. Require two independent
    // crops to agree, keeping every readable digit. Python verifies arithmetic.
    let rect = CGRect(
      x: (0.018 + r.x * 0.96) * w, y: r.y * h, width: r.width * 0.96 * w, height: r.height * h)
    if let value = try read(image, rect, pad: 3, scale: 2),
      value.range(of: #"^\$[0-9]{3}$"#, options: .regularExpression) != nil,
      value.suffix(2) == r.text.suffix(2), try read(image, rect, pad: 8, scale: 4) == value
    {
      print("Confirmed by crops", url.lastPathComponent, r.text, value)
      rows[i].text = value
    }
  }
  try JSONEncoder().encode(rows).write(to: output, options: .atomic)
}
