import Foundation

/// Where a converted game keeps what it writes: the same places as games/options.c and tests/w64/exe_main.c.
struct GameFolder: Equatable {
    let root: URL
    let executable: URL
    let log: URL

    var optionsFile: URL { root.appending(path: "options.txt") }

    /// - Parameters:
    ///   - home: the account's home. In the sandbox `$HOME` is the app's container, where only the log goes.
    init(app: URL, executableName: String, home: URL, containerHome: URL) {
        let named = (try? String(contentsOf: app.appending(path: "Contents/Resources/daisy-root"), encoding: .utf8))?
            .split(whereSeparator: \.isNewline).first.map(String.init) ?? ""
        if named.hasPrefix("~/") {
            root = home.appending(path: String(named.dropFirst(2)), directoryHint: .isDirectory)
        } else if !named.isEmpty {
            root = URL(filePath: named, directoryHint: .isDirectory)
        } else {
            root = app.deletingLastPathComponent()
        }
        executable = app.appending(path: "Contents/MacOS").appending(path: executableName)
        log = containerHome.appending(path: "Library/Logs/DAISY/\(executableName).log")
    }

    func saves(_ path: String) -> URL {
        root.appending(path: "data").appending(path: path, directoryHint: .isDirectory)
    }

    func readOptions(_ options: [GameOption]) -> OptionsFile {
        guard let text = try? String(contentsOf: optionsFile, encoding: .utf8) else { return OptionsFile(options: options) }
        return OptionsFile(text: text, options: options)
    }

    func write(_ file: OptionsFile, options: [GameOption]) throws {
        try Data(file.text(options: options).utf8).write(to: optionsFile, options: .atomic)
    }

    /// The saves in a folder the user chose: the folder itself or one directly in it, when it has the name the game gives
    /// it and holds a file. Hidden files do not count: the Finder leaves some in empty folders.
    static func savesToImport(in chosen: URL, named name: String) -> URL? {
        let candidates = [chosen.lastPathComponent == name ? chosen : nil, chosen.appending(path: name, directoryHint: .isDirectory)]
        return candidates.compactMap(\.self).first { folder in
            let files = FileManager.default.enumerator(at: folder, includingPropertiesForKeys: [.isRegularFileKey], options: .skipsHiddenFiles)
            return files?.contains { ($0 as? URL).flatMap { try? $0.resourceValues(forKeys: [.isRegularFileKey]).isRegularFile } == true } ?? false
        }
    }

    /// Puts a copy of `source` in the place of `saves`. The former saves are moved to a new folder beside `data`, which is
    /// returned (nil when there were none). They only leave their place once the copy is complete.
    func importSaves(from source: URL, to saves: URL, date: Date = .now, timeZone: TimeZone = .current) throws -> URL? {
        let files = FileManager.default
        let parent = saves.deletingLastPathComponent()
        try files.createDirectory(at: parent, withIntermediateDirectories: true)
        let incoming = parent.appending(path: ".import-\(UUID().uuidString)", directoryHint: .isDirectory)
        defer { try? files.removeItem(at: incoming) }
        try files.copyItem(at: source, to: incoming)
        guard files.fileExists(atPath: saves.path) else {
            try files.moveItem(at: incoming, to: saves)
            return nil
        }
        let time = date.formatted(Date.VerbatimFormatStyle(
            format: "\(year: .defaultDigits)-\(month: .twoDigits)-\(day: .twoDigits) \(hour: .twoDigits(clock: .twentyFourHour, hourCycle: .zeroBased)).\(minute: .twoDigits).\(second: .twoDigits)",
            timeZone: timeZone, calendar: Calendar(identifier: .gregorian)))
        let aside = root.appending(path: "Saves before import \(time)", directoryHint: .isDirectory)
        try files.createDirectory(at: aside, withIntermediateDirectories: false)
        let former = aside.appending(path: saves.lastPathComponent, directoryHint: .isDirectory)
        do {
            try files.moveItem(at: saves, to: former)
        } catch {
            try? files.removeItem(at: aside)
            throw error
        }
        do {
            try files.moveItem(at: incoming, to: saves)
        } catch {
            try files.moveItem(at: former, to: saves)
            try? files.removeItem(at: aside)
            throw error
        }
        return aside
    }
}
