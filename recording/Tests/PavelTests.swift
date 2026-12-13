import XCTest

final class PavelTests: XCTestCase {
    @MainActor
    func testDemo() throws {
        let app = XCUIApplication(bundleIdentifier: "org.lowkgenuine.TGEdited")
        app.launchArguments = ["--wait-for-pavel-draft", "-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
        app.launch()
        let folder = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let ready = folder.appendingPathComponent("pavel-ready")
        let instruction = folder.appendingPathComponent("input.txt")
        let done = folder.appendingPathComponent("done.txt")
        try Data().write(to: ready)
        let deadline = Date().addingTimeInterval(360)
        while Date() < deadline {
            guard let text = try? String(contentsOf: instruction, encoding: .utf8) else {
                Thread.sleep(forTimeInterval: 0.05)
                continue
            }
            try FileManager.default.removeItem(at: instruction)
            if text == "quit" { return }
            if text == "tree" {
                try app.debugDescription.write(to: folder.appendingPathComponent("tree.txt"), atomically: true, encoding: .utf8)
            } else {
                let v = text.split(separator: " ").compactMap { Double($0) }
                let point = app.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: v[0], dy: v[1]))
                if v[2] > 0 { point.press(forDuration: v[2]) } else { point.tap() }
            }
            try Data().write(to: done, options: .atomic)
        }
    }
}
