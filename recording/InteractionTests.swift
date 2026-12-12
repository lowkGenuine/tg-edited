import XCTest
import Vision

final class InteractionTests: XCTestCase {
    let chat = XCUIApplication(bundleIdentifier: "org.lowkgenuine.TGEdited")

    func still(_ name: String) {
        let shot = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        shot.name = name
        shot.lifetime = .keepAlways
        add(shot)
    }

    // Read pixels rather than relying on private view names or the accessibility value of a cached message.
    func find(_ pattern: String, timeout: Double = 8, last: Bool = false) throws -> XCUICoordinate {
        let deadline = Date().addingTimeInterval(timeout)
        var labels = [String]()
        repeat {
            let frame = XCUIScreen.main.screenshot().image
            let request = VNRecognizeTextRequest()
            request.recognitionLanguages = ["en-US"]
            request.usesLanguageCorrection = false
            let image = try XCTUnwrap(frame.cgImage)
            try VNImageRequestHandler(cgImage: image).perform([request])
            let observations = request.results ?? []
            labels = observations.compactMap { $0.topCandidates(1).first?.string }
            let matches = observations.filter {
                guard let text = $0.topCandidates(1).first?.string.lowercased() else { return false }
                return text.range(of: pattern, options: .regularExpression) != nil
            }.sorted { $0.boundingBox.midY > $1.boundingBox.midY }
            if let result = last ? matches.last : matches.first {
                let box = result.boundingBox
                return chat.coordinate(withNormalizedOffset: CGVector(dx: box.midX, dy: 1 - box.midY))
            }
            Thread.sleep(forTimeInterval: 0.3)
        } while Date() < deadline
        still("Missing step")
        throw NSError(domain: "Interaction", code: 1, userInfo: [NSLocalizedDescriptionKey: "Missing \\(pattern). Visible text: \\(labels)"])
    }

    func testPavel() throws {
        continueAfterFailure = false
        chat.launch()
        _ = try find("thank you so much", timeout: 50)
        let message = try find("love your designs")
        still("01 Edited and unsent draft")
        message.press(forDuration: 0.8)
        let reveal = try find("show original")
        still("02 Telegram menu")
        reveal.tap()
        Thread.sleep(forTimeInterval: 1.3)
        _ = try find("lmao|aint real designer|hate ur designs")
        _ = try find("thank you so much")
        still("03 Original and unsent draft")
        try find("^pavel$").tap()
        Thread.sleep(forTimeInterval: 0.8)
        try find("^more$").tap()
        try find("^block( user| pavel)?$").tap()
        Thread.sleep(forTimeInterval: 0.5)
        still("04 Block confirmation")
        try find("^block( pavel| user)?$", last: true).tap()
        Thread.sleep(forTimeInterval: 1)
        if let back = chat.buttons.matching(NSPredicate(format: "label BEGINSWITH[c] 'Back' OR label == 'Chats'")).allElementsBoundByIndex.first(where: { $0.isHittable }) {
            back.tap()
        } else {
            chat.coordinate(withNormalizedOffset: CGVector(dx: 0.01, dy: 0.50)).press(forDuration: 0.08,
                thenDragTo: chat.coordinate(withNormalizedOffset: CGVector(dx: 0.96, dy: 0.50)))
        }
        _ = try find("unblock")
        still("05 Blocked")
    }
}
