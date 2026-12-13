// Test the production state methods in isolation with SwiftSignalKit's actual lock.
// The Linux target replaces only the surrounding UIKit and chat controller types.
public enum EngineMessage { public typealias Id = Int }
enum UIAccessibility { static var isReduceMotionEnabled = false }
struct ControlledTransition {
    enum Curve { case easeInOut }
    let duration: Double
    let curve: Curve
    let interactive: Bool
}

final class Chat {
    var updates: [(Int, Double)] = []
    func requestMessageUpdate(_ id: Int, _ scroll: Bool, _ transition: ControlledTransition) {
        precondition(!scroll && !transition.interactive)
        updates.append((id, transition.duration))
    }

    // INSERT_STATE
}

let chat = Chat()
let anotherChat = Chat()
chat.revealOriginal(for: 1, edited: "new")
precondition(chat.updates.isEmpty)
chat.setOriginal("old", for: 1, edited: "new")
precondition(chat.original(for: 1, edited: "new", revealed: false) == "old")
precondition(anotherChat.original(for: 1, edited: "new", revealed: false) == nil)
precondition(chat.original(for: 2, edited: "new", revealed: false) == nil)
chat.revealOriginal(for: 1, edited: "unrelated edit")
precondition(chat.updates.isEmpty)
chat.revealOriginal(for: 1, edited: "new")
chat.revealOriginal(for: 1, edited: "new")
precondition(chat.updates.count == 1 && chat.updates[0].0 == 1 && chat.updates[0].1 == 0.66)
precondition(chat.original(for: 1, edited: "new", revealed: true) == "old")
precondition(chat.original(for: 1, edited: "new", revealed: false) == nil)
precondition(chat.original(for: 1, edited: "newer", revealed: true) == nil)
chat.setOriginal(nil, for: 1, edited: "new")
precondition(chat.original(for: 1, edited: "new", revealed: true) == nil)
UIAccessibility.isReduceMotionEnabled = true
chat.setOriginal("v1", for: 2, edited: "v2")
chat.revealOriginal(for: 2, edited: "v2")
precondition(chat.updates.count == 2 && chat.updates[1].1 == 0)
print("Reveal state passed: absent, per-chat isolation, stale, idempotent, removal, Reduce Motion.")
