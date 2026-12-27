import SwiftUI

struct LauncherApp: App {
    @State private var model: LauncherModel?

    init() {
        let app = Bundle.main.bundleURL
        let name = Bundle.main.object(forInfoDictionaryKey: "CFBundleExecutable") as? String ?? ""
        let account = getpwuid(getuid()).map { URL(filePath: String(cString: $0.pointee.pw_dir)) } ?? URL.homeDirectory
        let folder = GameFolder(app: app, executableName: name, home: account, containerHome: URL.homeDirectory)
        let game = try? GameDescription.load(from: app.appending(path: "Contents/Resources/daisy-game.json"))
        let title = Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String ?? name
        _model = State(initialValue: game.map { LauncherModel(game: $0, name: title, folder: folder) })
    }

    var body: some Scene {
        Window(model?.title ?? "DAISY", id: "launcher") {
            if let model {
                LauncherView(model: model)
                    .task { comeToFront() }
            } else {
                ContentUnavailableView(Texts(language: .preferred()).noDescription, systemImage: "exclamationmark.triangle")
                    .frame(minWidth: 420, minHeight: 240)
            }
        }
        .windowResizability(.contentSize)
    }

    /// macOS opens the window of an app started from a Terminal beneath the Terminal's own, where nothing tells that
    /// the game waits for a click. Activation alone is only a request, which macOS may refuse.
    private func comeToFront() {
        NSApplication.shared.activate()
        for window in NSApplication.shared.windows where window.canBecomeMain { window.orderFrontRegardless() }
    }
}
