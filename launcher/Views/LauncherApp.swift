import SwiftUI

struct LauncherApp: App {
    @State private var model: LauncherModel?

    init() {
        let app = Bundle.main.bundleURL
        let name = Bundle.main.object(forInfoDictionaryKey: "CFBundleExecutable") as? String ?? ""
        let account = getpwuid(getuid()).map { URL(filePath: String(cString: $0.pointee.pw_dir)) } ?? URL.homeDirectory
        let folder = GameFolder(app: app, executableName: name, home: account, containerHome: URL.homeDirectory)
        let game = try? GameDescription.load(from: app.appending(path: "Contents/Resources/daisy-game.json"))
        _model = State(initialValue: game.map { LauncherModel(game: $0, folder: folder) })
    }

    var body: some Scene {
        Window(model?.game.title ?? "DAISY", id: "launcher") {
            if let model {
                LauncherView(model: model)
            } else {
                ContentUnavailableView(Texts(language: .preferred()).noDescription, systemImage: "exclamationmark.triangle")
                    .frame(minWidth: 420, minHeight: 240)
            }
        }
        .windowResizability(.contentSize)
    }
}
