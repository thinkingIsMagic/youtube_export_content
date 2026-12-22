import Foundation
import Vision
import CoreGraphics

// Accept fixed-size gray frames on stdin and emit one JSON array per frame.
let width = Int(CommandLine.arguments[1])!
let height = Int(CommandLine.arguments[2])!
let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.recognitionLanguages = CommandLine.arguments[3].components(separatedBy: ",")
request.usesLanguageCorrection = false
request.minimumTextHeight = 0.009
let input = FileHandle.standardInput
let size = width * height
var last = Data()
while true {
    let data = input.readData(ofLength: size)
    if data.count == 0 { break }
    if data.count != size { exit(2) }
    try autoreleasepool {
        if data == last {
            print("null")
            return
        }
        last = data
        guard let provider = CGDataProvider(data: data as CFData),
              let image = CGImage(width: width, height: height, bitsPerComponent: 8,
                bitsPerPixel: 8, bytesPerRow: width, space: CGColorSpaceCreateDeviceGray(),
                bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.none.rawValue),
                provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent)
        else { exit(3) }
        try VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
        var rows = [[Any]]()
        for line in request.results ?? [] {
            if let word = line.topCandidates(1).first {
                let box = line.boundingBox
                rows.append([word.string, Int(word.confidence * 100),
                             Int(box.minX * 1000), Int((1-box.maxY) * 1000),
                             Int(box.width * 1000), Int(box.height * 1000)])
            }
        }
        let json = try JSONSerialization.data(withJSONObject: rows)
        print(String(decoding: json, as: UTF8.self))
    }
    fflush(stdout)
}
