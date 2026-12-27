import Foundation

/// Where a converted game keeps what it writes: the same places as games/options.c and tests/w64/exe_main.c.
struct GameFolder: Equatable {
    let root: URL
    let executable: URL
    private let logs: URL

    var optionsFile: URL { root.appending(path: "options.txt") }

    /// The log of the program of this app that ran last, nil when none did. An app can hold several games, each a program
    /// of its own beside the first one, with its own log. Without a sandbox the logs of other apps are in the same folder.
    var lastLog: URL? {
        let programs = (try? FileManager.default.contentsOfDirectory(atPath: executable.deletingLastPathComponent().path)) ?? []
        let dated = Set(programs + [executable.lastPathComponent]).compactMap { name -> (log: URL, date: Date)? in
            let log = logs.appending(path: "\(name).log")
            let date = try? FileManager.default.attributesOfItem(atPath: log.path)[.modificationDate] as? Date
            return date.map { (log, $0) }
        }
        return dated.max { $0.date < $1.date }?.log
    }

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
        logs = containerHome.appending(path: "Library/Logs/DAISY", directoryHint: .isDirectory)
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

    /// What to import from a folder the user chose, and the place it goes to; nil when it holds no saves of the game.
    ///
    /// The saves are at the end of a chain of folders, such as `AppData/Game/users/1/saves`, and the user may have copied
    /// any of them. `saveFiles` lets the launcher know which by what is in it, whatever its name is now. A folder above the
    /// saves gives only them; one in the saves goes to its own place there.
    func savesToImport(in chosen: URL, saves path: String, saveFiles: String?) -> (source: URL, place: URL)? {
        let top = path.split(separator: "/").map(String.init)
        if let saveFiles, let pattern = saveFiles.split(separator: "/").last, pattern.hasPrefix("*.") {
            let chain = top + saveFiles.split(separator: "/").dropLast().map(String.init)
            let suffix = pattern.dropFirst()
            for level in 0...chain.count where Self.holdsFile(ending: suffix, directlyIn: Self.folder(chain[level...], in: chosen)) {
                guard level > top.count else { return (Self.folder(top[level...], in: chosen), saves(path)) }
                return (chosen, Self.folder(chain[top.count..<level], in: saves(path)))
            }
        }
        guard let name = top.last else { return nil }
        let candidates = [chosen.lastPathComponent == name ? chosen : nil, Self.folder([name], in: chosen)]
        return candidates.compactMap(\.self).first(where: Self.holdsFile).map { ($0, saves(path)) }
    }

    private static func folder(_ names: some Sequence<String>, in parent: URL) -> URL {
        names.reduce(parent) { $0.appending(path: $1, directoryHint: .isDirectory) }
    }

    private static func holdsFile(ending suffix: Substring, directlyIn folder: URL) -> Bool {
        let files = try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil, options: .skipsHiddenFiles)
        return files?.contains { $0.lastPathComponent.hasSuffix(suffix) } ?? false
    }

    /// Hidden files do not count: the Finder leaves some in empty folders.
    private static func holdsFile(_ folder: URL) -> Bool {
        let files = FileManager.default.enumerator(at: folder, includingPropertiesForKeys: [.isRegularFileKey], options: .skipsHiddenFiles)
        return files?.contains { ($0 as? URL).flatMap { try? $0.resourceValues(forKeys: [.isRegularFileKey]).isRegularFile } == true } ?? false
    }

    /// Puts a copy of `source` in the place of `place`, a folder of the program's data. What was there is moved to a new folder beside `data`, which is
    /// returned (nil when there was nothing), under the same folders. It only leaves its place once the copy is complete.
    func importSaves(from source: URL, to place: URL, named path: String, date: Date = .now, timeZone: TimeZone = .current) throws -> URL? {
        let files = FileManager.default
        let parent = place.deletingLastPathComponent()
        try files.createDirectory(at: parent, withIntermediateDirectories: true)
        let incoming = parent.appending(path: ".import-\(UUID().uuidString)", directoryHint: .isDirectory)
        defer { try? files.removeItem(at: incoming) }
        try files.copyItem(at: source, to: incoming)
        guard files.fileExists(atPath: place.path) else {
            try files.moveItem(at: incoming, to: place)
            return nil
        }
        let time = date.formatted(Date.VerbatimFormatStyle(
            format: "\(year: .defaultDigits)-\(month: .twoDigits)-\(day: .twoDigits) \(hour: .twoDigits(clock: .twentyFourHour, hourCycle: .zeroBased)).\(minute: .twoDigits).\(second: .twoDigits)",
            timeZone: timeZone, calendar: Calendar(identifier: .gregorian)))
        let aside = root.appending(path: "Saves before import \(time)", directoryHint: .isDirectory)
        try files.createDirectory(at: aside, withIntermediateDirectories: false)
        let former = aside.appending(path: path, directoryHint: .isDirectory)
        do {
            try files.createDirectory(at: former.deletingLastPathComponent(), withIntermediateDirectories: true)
            try files.moveItem(at: place, to: former)
        } catch {
            try? files.removeItem(at: aside)
            throw error
        }
        do {
            try files.moveItem(at: incoming, to: place)
        } catch {
            try files.moveItem(at: former, to: place)
            try? files.removeItem(at: aside)
            throw error
        }
        return aside
    }
}
