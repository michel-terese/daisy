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

    /// Copies the saves into a new folder of `destination`, named after the game and the time; nothing is replaced.
    static func copySaves(from saves: URL, to destination: URL, title: String, date: Date = .now, timeZone: TimeZone = .current) throws -> URL {
        let time = date.formatted(Date.VerbatimFormatStyle(
            format: "\(year: .defaultDigits)-\(month: .twoDigits)-\(day: .twoDigits) \(hour: .twoDigits(clock: .twentyFourHour, hourCycle: .zeroBased)).\(minute: .twoDigits).\(second: .twoDigits)",
            timeZone: timeZone, calendar: Calendar(identifier: .gregorian)))
        let name = title.replacing(":", with: " -").replacing("/", with: "-")
        let copy = destination.appending(path: "\(name) \(time)", directoryHint: .isDirectory)
        try FileManager.default.copyItem(at: saves, to: copy)
        return copy
    }
}
