import Foundation
import Observation

/// Makes the installer of the game while the window shows how far it is.
@Observable @MainActor
final class PackageMaker {
    let package: InstallerPackage
    private(set) var isRunning = false
    private(set) var progress = 0.0
    private(set) var remaining: Duration?
    @ObservationIgnored private var process: Process?
    @ObservationIgnored private var isCancelled = false
    @ObservationIgnored private let temporary: URL
    /// The folder `pkgbuild` made for its first file. It removes it itself, unless it is stopped.
    @ObservationIgnored private var firstFolder: URL?

    /// How much of the time `pkgbuild` spends on its first file, before it writes the package.
    private static let firstPart = 0.87
    /// In the app's temporary folder: the path of `firstFolder`, which may be on another disk.
    private static let record = "first-folder.txt"

    init(package: InstallerPackage, temporary: URL = URL.temporaryDirectory) {
        self.package = package
        self.temporary = temporary
    }

    /// The package made in `place`; nil when it was cancelled.
    func make(in place: URL) async throws -> URL? {
        guard !isRunning else { return nil }
        isRunning = true
        isCancelled = false
        progress = 0
        remaining = nil
        firstFolder = nil
        let activity = ProcessInfo.processInfo.beginActivity(options: [.userInitiated, .idleSystemSleepDisabled], reason: "Making an installer")
        let work = temporary.appending(path: "installer-\(UUID().uuidString)", directoryHint: .isDirectory)
        // the package takes its name once it is whole
        let partial = place.appending(path: ".installer-\(UUID().uuidString)", directoryHint: .isDirectory)
        defer {
            for leftover in [firstFolder, partial, work].compactMap(\.self) { try? FileManager.default.removeItem(at: leftover) }
            ProcessInfo.processInfo.endActivity(activity)
            isRunning = false
        }
        let size = await Self.size(of: package.app)
        try FileManager.default.createDirectory(at: work, withIntermediateDirectories: true)
        try FileManager.default.createDirectory(at: partial, withIntermediateDirectories: false)
        // macOS refuses to run a script that a sandboxed app wrote, except in a folder the user chose (convert.sh asks for
        // that right, com.apple.security.files.user-selected.executable)
        let scripts = partial.appending(path: "scripts"), components = work.appending(path: "components.plist")
        try package.writeScripts(in: scripts)
        try PropertyListSerialization.data(fromPropertyList: [String](), format: .xml, options: 0).write(to: components)
        let isDirect = await canWrite(in: partial, components: components, work: work)
        if isCancelled { return nil }
        let needs: [(folder: URL, times: Int)] = isDirect ? [(folder: place, times: 2)] : [(folder: work, times: 2), (folder: place, times: 1)]
        try InstallerPackage.check(size: size, needs: needs, place: place)
        if let archive = package.archiveArguments(scripts: scripts) { try await run("/usr/bin/tar", archive, in: work) }
        if isCancelled { return nil }
        let output = partial.appending(path: "installer.pkg"), made = isDirect ? output : work.appending(path: "installer.pkg")
        let items = Self.items(for: made), before = Set(Self.firstFolders(in: items))
        let watch = Task { await follow(size: size, items: items, before: before, work: work, partial: partial, isDirect: isDirect) }
        defer { watch.cancel() }
        do {
            // stopped at once, its folder may not have been seen yet
            defer { findFirstFolder(in: items, before: before, work: work) }
            try await run("/usr/bin/pkgbuild", package.arguments(scripts: scripts, components: components, output: made), in: work)
        }
        // cp would copy the quarantine mark a sandboxed app's files get in its temporary folder
        if !isDirect { try await run("/bin/dd", ["if=\(made.path)", "of=\(output.path)", "bs=8m"], in: work) }
        if isCancelled { return nil }
        let file = package.file(in: place)
        try FileManager.default.moveItem(at: output, to: file)
        do { try package.markOrigin(of: file) } catch { try? FileManager.default.removeItem(at: file); throw error }
        return file
    }

    func cancel() {
        isCancelled = true
        process?.terminate()
    }

    @concurrent private static func size(of folder: URL) async -> Int64 { InstallerPackage.size(of: folder) }

    private func run(_ tool: String, _ arguments: [String], in work: URL) async throws {
        guard !isCancelled else { return }
        let log = work.appending(path: "log.txt")
        try Data().write(to: log)
        let handle = try FileHandle(forWritingTo: log)
        defer { try? handle.close() }
        let process = Process()
        process.executableURL = URL(filePath: tool)
        process.arguments = arguments
        process.standardOutput = handle
        process.standardError = handle
        self.process = process
        defer { self.process = nil }
        try await withCheckedThrowingContinuation { (done: CheckedContinuation<Void, any Error>) in
            process.terminationHandler = { _ in done.resume() }
            do {
                try process.run()
            } catch {
                process.terminationHandler = nil
                done.resume(throwing: error)
            }
        }
        guard process.terminationStatus != 0, !isCancelled else { return }
        let lines = ((try? String(contentsOf: log, encoding: .utf8)) ?? "").split(whereSeparator: \.isNewline)
        throw InstallerPackage.Failure.tool(String(lines.first { $0.contains("rror") } ?? lines.last ?? "\(tool): \(process.terminationStatus)"))
    }

    /// Whether `pkgbuild` can work on the disk of `folder`: it cannot on exFAT, nor maybe on a server. It is asked to with
    /// an empty package, which takes less than a second.
    private func canWrite(in folder: URL, components: URL, work: URL) async -> Bool {
        let root = work.appending(path: "empty", directoryHint: .isDirectory), output = folder.appending(path: "empty.pkg")
        defer { try? FileManager.default.removeItem(at: output) }
        do {
            try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
            try await run("/usr/bin/pkgbuild", ["--root", root.path, "--component-plist", components.path, "--identifier", "empty", "--version", "1", output.path], in: work)
            return FileManager.default.fileExists(atPath: output.path)
        } catch { return false }
    }

    private func follow(size: Int64, items: URL, before: Set<URL>, work: URL, partial: URL, isDirect: Bool) async {
        let start = Date.now
        while !Task.isCancelled {
            func part(_ folder: URL?) -> Double {
                guard let folder else { return 0 }
                return min(1, Double(InstallerPackage.size(of: folder)) / Double(max(size, 1)))
            }
            findFirstFolder(in: items, before: before, work: work)
            let copied = isDirect ? 0 : part(partial), written = copied > 0.001 ? 1 : part(isDirect ? partial : work)
            let first = written > 0.001 ? 1 : part(firstFolder)
            let made = Self.firstPart * first + (1 - Self.firstPart) * written
            progress = max(progress, isDirect ? made : 0.9 * made + 0.1 * copied)
            if progress > 0.02 { remaining = .seconds(Date.now.timeIntervalSince(start) * (1 - progress) / progress) }
            try? await Task.sleep(for: .seconds(1))
        }
    }

    /// Where `pkgbuild` makes the folder of its first file: macOS chooses it on the disk of the package.
    private static func items(for output: URL) -> URL {
        guard let own = try? FileManager.default.url(for: .itemReplacementDirectory, in: .userDomainMask, appropriateFor: output, create: true) else {
            return URL.temporaryDirectory.appending(path: "TemporaryItems", directoryHint: .isDirectory)
        }
        try? FileManager.default.removeItem(at: own)
        return own.deletingLastPathComponent()
    }

    private static func firstFolders(in items: URL) -> [URL] {
        let folders = (try? FileManager.default.contentsOfDirectory(at: items, includingPropertiesForKeys: nil)) ?? []
        return folders.filter { $0.lastPathComponent.hasPrefix("NSIRD_pkgbuild_") }
    }

    /// On another disk the folder is shared with other apps: only the one that came with this package is taken.
    private func findFirstFolder(in items: URL, before: Set<URL>, work: URL) {
        guard firstFolder == nil, let folder = Self.firstFolders(in: items).first(where: { !before.contains($0) }) else { return }
        firstFolder = folder
        try? Data(folder.path.utf8).write(to: work.appending(path: Self.record))
    }

    /// What a launcher that was stopped by force left: it can be as large as the game. Only in the sandbox, where the
    /// temporary folder is this app's own.
    func removeLeftovers(environment: [String: String] = ProcessInfo.processInfo.environment) {
        guard environment["APP_SANDBOX_CONTAINER_ID"] != nil, !isRunning else { return }
        let own = (try? FileManager.default.contentsOfDirectory(at: temporary, includingPropertiesForKeys: nil)) ?? []
        for folder in own where folder.lastPathComponent.hasPrefix("installer-") {
            if let path = try? String(contentsOf: folder.appending(path: Self.record), encoding: .utf8) {
                let first = URL(filePath: path)
                if first.lastPathComponent.hasPrefix("NSIRD_pkgbuild_") { try? FileManager.default.removeItem(at: first) }
            }
            try? FileManager.default.removeItem(at: folder)
        }
        for folder in Self.firstFolders(in: temporary.appending(path: "TemporaryItems", directoryHint: .isDirectory)) { try? FileManager.default.removeItem(at: folder) }
    }
}
