import Foundation
import Observation

/// Makes the installer of the game while the window shows how far it is.
@Observable @MainActor
final class PackageMaker {
    let package: InstallerPackage
    private(set) var isRunning = false
    private(set) var progress = 0.0
    private(set) var remaining: Duration?
    @ObservationIgnored private var work: Task<URL, any Error>?
    @ObservationIgnored private let temporary: URL

    init(package: InstallerPackage, temporary: URL = URL.temporaryDirectory) {
        self.package = package
        self.temporary = temporary
    }

    /// The package made in `place`; nil when it was cancelled.
    func make(in place: URL) async throws -> URL? {
        guard !isRunning else { return nil }
        isRunning = true
        progress = 0
        remaining = nil
        let activity = ProcessInfo.processInfo.beginActivity(options: [.userInitiated, .idleSystemSleepDisabled], reason: "Making an installer")
        defer {
            work = nil
            ProcessInfo.processInfo.endActivity(activity)
            isRunning = false
        }
        let work = Task { try await write(in: place) }
        self.work = work
        do { return try await work.value } catch {
            if work.isCancelled { return nil }
            throw error
        }
    }

    func cancel() { work?.cancel() }

    private func write(in place: URL) async throws -> URL {
        let folder = temporary.appending(path: "installer-\(UUID().uuidString)", directoryHint: .isDirectory)
        // the package takes its name once it is whole
        let partial = place.appending(path: ".installer-\(UUID().uuidString).pkg")
        defer { for leftover in [folder, partial] { try? FileManager.default.removeItem(at: leftover) } }
        let scripts = folder.appending(path: "scripts"), archive = folder.appending(path: "scripts.cpgz")
        try package.writeScripts(in: scripts)
        if let arguments = package.archiveArguments(scripts: scripts) { try await Self.run("/usr/bin/tar", arguments) }
        try await Self.run("/usr/bin/tar", InstallerPackage.scriptsArguments(scripts: scripts, archive: archive))
        let content = try await Self.content(of: package.app)
        try InstallerPackage.check(size: content.fileSize, place: place)
        let information = Data(package.information(files: content.items.count, size: content.fileSize).utf8), start = Date.now
        try await PackageWriter(content: content).write(to: partial) { part in
            Task { @MainActor in self.follow(part, since: start) }
        } others: { [content] sums in
            let list = folder.appending(path: "list.txt"), bom = folder.appending(path: "Bom")
            try Data(content.list(sums: sums).utf8).write(to: list)
            try await Self.run("/usr/bin/mkbom", ["-i", list.path, bom.path])
            return try [("Bom", Data(contentsOf: bom)), ("Scripts", Data(contentsOf: archive)), ("PackageInfo", information)]
        }
        try Task.checkCancellation()
        let file = package.file(in: place)
        try FileManager.default.moveItem(at: partial, to: file)
        do { try package.markOrigin(of: file) } catch { try? FileManager.default.removeItem(at: file); throw error }
        return file
    }

    private func follow(_ part: Double, since start: Date) {
        guard part > progress else { return }
        progress = part
        if part > 0.02 { remaining = .seconds(Date.now.timeIntervalSince(start) * (1 - part) / part) }
    }

    @concurrent private static func content(of app: URL) async throws -> PackageContent { try PackageContent(of: app) }

    /// Runs a tool that ends soon. What it says is in the error when it fails.
    @concurrent private static func run(_ tool: String, _ arguments: [String]) async throws {
        try Task.checkCancellation()
        let process = Process(), output = Pipe()
        process.executableURL = URL(filePath: tool)
        process.arguments = arguments
        process.standardOutput = output
        process.standardError = output
        try process.run()
        let said = try output.fileHandleForReading.readToEnd() ?? Data()
        process.waitUntilExit()
        guard process.terminationStatus != 0 else { return }
        let lines = String(decoding: said, as: UTF8.self).split(whereSeparator: \.isNewline)
        throw InstallerPackage.Failure.tool(String(lines.last ?? "\(tool): \(process.terminationStatus)"))
    }

    /// What a launcher that was stopped by force left. Only in the sandbox, where the temporary folder is this app's own.
    func removeLeftovers(environment: [String: String] = ProcessInfo.processInfo.environment) {
        guard environment["APP_SANDBOX_CONTAINER_ID"] != nil, !isRunning else { return }
        let own = (try? FileManager.default.contentsOfDirectory(at: temporary, includingPropertiesForKeys: nil)) ?? []
        for folder in own where folder.lastPathComponent.hasPrefix("installer-") { try? FileManager.default.removeItem(at: folder) }
    }
}
