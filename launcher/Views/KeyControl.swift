import AppKit
import SwiftUI

/// A key of the game, chosen by pressing it.
struct KeyControl: View {
    let label: String
    let texts: Texts
    @Binding var code: Int
    @State private var monitor: Any?

    var body: some View {
        LabeledContent(label) {
            Button(monitor == nil ? GameKey(code: code).name : texts.pressKey, action: toggle)
                .accessibilityLabel(label)
                .accessibilityValue(GameKey(code: code).name)
        }
        .onDisappear(perform: stop)
    }

    private func toggle() {
        guard monitor == nil else { return stop() }
        monitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { event in
            // ⌘Q and the like stay the launcher's
            guard !event.modifierFlags.contains(.command) else { return event }
            let key = GameKey(code: Int(event.keyCode))
            if key.isUsable { code = key.code }
            stop()
            return nil
        }
    }

    private func stop() {
        if let monitor { NSEvent.removeMonitor(monitor) }
        monitor = nil
    }
}
