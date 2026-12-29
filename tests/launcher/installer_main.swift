// The launcher's PackageMaker in a sandboxed app of its own, for installer.py. macOS gives an app the folder it is asked to
// open as it does one chosen in a panel: open -n -W -a Logic.app <place> --args <app> <DAISY folder> [cancel]
// What came of it goes to result.txt in the app's container.
import AppKit

final class Test: NSObject, NSApplicationDelegate {
    func application(_ application: NSApplication, open urls: [URL]) {
        Task {
            let result = await make(in: urls[0])
            try? Data(result.utf8).write(to: URL.homeDirectory.appending(path: "result.txt"))
            exit(0)
        }
    }

    private func make(in place: URL) async -> String {
        let arguments = CommandLine.arguments, app = URL(filePath: arguments[1])
        guard let package = InstallerPackage(app: app, folder: URL(filePath: arguments[2]), title: app.deletingPathExtension().lastPathComponent,
                                             identifier: Bundle(url: app)?.bundleIdentifier ?? "") else { return "none" }
        let maker = PackageMaker(package: package)
        var highest = 0.0
        let watch = Task { while !Task.isCancelled { highest = max(highest, maker.progress); try? await Task.sleep(for: .milliseconds(100)) } }
        defer { watch.cancel() }
        if arguments.count == 4 { Task { try? await Task.sleep(for: .milliseconds(400)); maker.cancel() } }
        do {
            let file = try await maker.make(in: place)
            return "\(file?.lastPathComponent ?? "cancelled") \(highest > 0.2 && !maker.isRunning ? "followed" : "\(highest)")"
        } catch { return "\(error)" }
    }
}

@main
enum Main {
    static func main() {
        let test = Test(), application = NSApplication.shared
        application.setActivationPolicy(.accessory)
        application.delegate = test
        withExtendedLifetime(test) { application.run() }
    }
}
