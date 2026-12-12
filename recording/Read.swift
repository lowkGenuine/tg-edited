import Foundation
import Vision

// Observe the app as rendered, including the text inside the custom Telegram display nodes.
struct Row: Encodable {
    let text: String
    let x, y: Double
}

let request = VNRecognizeTextRequest()
request.recognitionLanguages = ["en-US"]
request.usesLanguageCorrection = false
let url = URL(fileURLWithPath: CommandLine.arguments[1])
try VNImageRequestHandler(url: url, options: [:]).perform([request])
let rows = (request.results ?? []).compactMap { observation -> Row? in
    guard let candidate = observation.topCandidates(1).first else { return nil }
    let box = observation.boundingBox
    return Row(text: candidate.string, x: Double(box.midX), y: 1 - Double(box.midY))
}
FileHandle.standardOutput.write(try JSONEncoder().encode(rows))
