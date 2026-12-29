import AppKit

/// Quitting stops the installer being made: `pkgbuild` would go on alone, and leave a file as large as the game.
final class LauncherDelegate: NSObject, NSApplicationDelegate {
    var maker: PackageMaker?

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard let maker, maker.isRunning else { return .terminateNow }
        maker.cancel()
        Task {
            while maker.isRunning { try? await Task.sleep(for: .milliseconds(100)) }
            sender.reply(toApplicationShouldTerminate: true)
        }
        return .terminateLater
    }
}
