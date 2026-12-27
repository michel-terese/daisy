import Foundation

/// options.txt: one "<id>=<value>" a line, the last one of an id counts. The game reads it before it starts.
struct OptionsFile: Equatable {
    private static let launcherKey = "launcher"

    /// Whether the launcher comes up when the app is opened.
    var showsLauncher = true
    /// A value for every option of the game.
    var values: [String: OptionValue]

    init(options: [GameOption]) {
        values = Dictionary(uniqueKeysWithValues: options.map { ($0.id, $0.defaultValue) })
    }

    /// Lines that are not a value of an option are left out: that option has its default.
    init(text: String, options: [GameOption]) {
        self.init(options: options)
        var lines: [String: String] = [:]
        for line in text.split(whereSeparator: \.isNewline) {
            let parts = line.split(separator: "=", maxSplits: 1, omittingEmptySubsequences: false)
            if parts.count == 2 { lines[String(parts[0])] = String(parts[1]) }
        }
        showsLauncher = lines[Self.launcherKey] != "off"
        for option in options where option.offPreference == nil {
            if let value = lines[option.id].flatMap(option.value(from:)) { values[option.id] = value }
        }
    }

    func text(options: [GameOption]) -> String {
        let choices = options.filter { $0.offPreference == nil }.map { "\($0.id)=\(values[$0.id] ?? $0.defaultValue)" }
        return (["\(Self.launcherKey)=\(showsLauncher ? "on" : "off")"] + choices).joined(separator: "\n") + "\n"
    }
}
