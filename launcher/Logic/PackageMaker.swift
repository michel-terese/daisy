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

    /// How much of the time `pkgbuild` spends on its first file, before it writes the package.
    private static let firstPart = 0.87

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
        let activity = ProcessInfo.processInfo.beginActivity(options: [.userInitiated, .idleSystemSleepDisabled], reason: "Making an installer")
        let work = temporary.appending(path: "installer-\(UUID().uuidString)", directoryHint: .isDirectory)
        // the package takes its name once it is whole
        let partial = place.appending(path: ".installer-\(UUID().uuidString)", directoryHint: .isDirectory)
        let start = Date.now
        defer {
            for leftover in [work, partial] + contents(since: start) { try? FileManager.default.removeItem(at: leftover) }
            ProcessInfo.processInfo.endActivity(activity)
            isRunning = false
        }
        let size = await Self.size(of: package.app)
        try FileManager.default.createDirectory(at: work, withIntermediateDirectories: true)
        try InstallerPackage.check(size: size, temporary: work, place: place)
        try FileManager.default.createDirectory(at: partial, withIntermediateDirectories: false)
        // macOS refuses to run a script that a sandboxed app wrote, except in a folder the user chose (convert.sh asks for
        // that right, com.apple.security.files.user-selected.executable)
        let scripts = partial.appending(path: "scripts"), components = work.appending(path: "components.plist")
        try package.writeScripts(in: scripts)
        try PropertyListSerialization.data(fromPropertyList: [String](), format: .xml, options: 0).write(to: components)
        if let archive = package.archiveArguments(scripts: scripts) { try await run("/usr/bin/tar", archive, in: work) }
        if isCancelled { return nil }
        let output = partial.appending(path: "installer.pkg")
        let watch = Task { await follow(size: size, partial: partial, since: start) }
        defer { watch.cancel() }
        try await run("/usr/bin/pkgbuild", package.arguments(scripts: scripts, components: components, output: output), in: work)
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

    private func follow(size: Int64, partial: URL, since start: Date) async {
        while !Task.isCancelled {
            func part(_ folders: [URL]) -> Double {
                min(1, Double(folders.reduce(0) { $0 + InstallerPackage.size(of: $1) }) / Double(max(size, 1)))
            }
            let written = part([partial]), first = written > 0.001 ? 1 : part(contents(since: start))
            progress = max(progress, Self.firstPart * first + (1 - Self.firstPart) * written)
            if progress > 0.02 { remaining = .seconds(Date.now.timeIntervalSince(start) * (1 - progress) / progress) }
            try? await Task.sleep(for: .seconds(1))
        }
    }

    /// The folders `pkgbuild` made for its first file. It removes them itself, unless it is stopped.
    private func contents(since start: Date) -> [URL] {
        let items = temporary.appending(path: "TemporaryItems", directoryHint: .isDirectory)
        let folders = (try? FileManager.default.contentsOfDirectory(at: items, includingPropertiesForKeys: [.creationDateKey])) ?? []
        return folders.filter {
            guard $0.lastPathComponent.hasPrefix("NSIRD_pkgbuild_") else { return false }
            return ((try? $0.resourceValues(forKeys: [.creationDateKey]).creationDate) ?? .distantPast) > start.addingTimeInterval(-1)
        }
    }

    /// What a launcher that was stopped by force left: it can be as large as the game. Only in the sandbox, where the
    /// temporary folder is this app's own.
    func removeLeftovers(environment: [String: String] = ProcessInfo.processInfo.environment) {
        guard environment["APP_SANDBOX_CONTAINER_ID"] != nil, !isRunning else { return }
        for folder in contents(since: .distantPast) { try? FileManager.default.removeItem(at: folder) }
        let own = (try? FileManager.default.contentsOfDirectory(at: temporary, includingPropertiesForKeys: nil)) ?? []
        for folder in own where folder.lastPathComponent.hasPrefix("installer-") { try? FileManager.default.removeItem(at: folder) }
    }
}
