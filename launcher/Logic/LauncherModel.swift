import Foundation
import Observation

/// The choices shown in the window, and what its buttons do.
@Observable @MainActor
final class LauncherModel {
    let game: GameDescription
    let folder: GameFolder
    let language: Language
    private let environment: [String: String]
    private let startGame: @MainActor (String) -> Int32
    private var file: OptionsFile
    var problem: String?

    init(game: GameDescription, folder: GameFolder, language: Language = .preferred(),
         environment: [String: String] = ProcessInfo.processInfo.environment,
         startGame: @escaping @MainActor (String) -> Int32 = GameStarter.start) {
        self.game = game
        self.folder = folder
        self.language = language
        self.environment = environment
        self.startGame = startGame
        file = folder.readOptions(game.options)
    }

    var texts: Texts { Texts(language: language) }
    var mainOptions: [GameOption] { game.options.filter { !$0.isAdvanced } }
    var advancedOptions: [GameOption] { game.options.filter(\.isAdvanced) }
    var saves: URL { folder.saves(game.saves) }
    var hasSaves: Bool { FileManager.default.fileExists(atPath: saves.path) }
    var hasLog: Bool { FileManager.default.fileExists(atPath: folder.log.path) }
    var hasDefaults: Bool { game.options.allSatisfy { value(of: $0) == $0.defaultValue } }

    var hidesLauncher: Bool {
        get { !file.showsLauncher }
        set { file.showsLauncher = !newValue }
    }

    func value(of option: GameOption) -> OptionValue {
        file.values[option.id] ?? option.defaultValue
    }

    func set(_ value: OptionValue, for option: GameOption) {
        if let value = option.value(from: value.description) { file.values[option.id] = value }
    }

    /// The variable, already set where the app was started from, that decides instead of this option.
    func deciding(_ option: GameOption) -> String? {
        option.variables.first { environment[$0] != nil }
    }

    func restoreDefaults() {
        for option in game.options { file.values[option.id] = option.defaultValue }
    }

    /// Writes the choices, then starts the game. When they cannot be written the game is not started without them.
    func play() {
        guard save() else { return }
        let error = startGame(folder.executable.path)
        if error != 0 { problem = texts.notStarted(String(cString: strerror(error))) }
    }

    @discardableResult
    func save() -> Bool {
        do {
            try folder.write(file, options: game.options)
            return true
        } catch {
            problem = texts.notWritten(error.localizedDescription)
            return false
        }
    }

    /// The copy made in a folder the user chose, or nil after a problem.
    func copySaves(to destination: Result<URL, any Error>) -> URL? {
        do {
            let chosen = try destination.get()
            let opened = chosen.startAccessingSecurityScopedResource()
            defer { if opened { chosen.stopAccessingSecurityScopedResource() } }
            return try GameFolder.copySaves(from: saves, to: chosen, title: game.title)
        } catch {
            problem = texts.notCopied(error.localizedDescription)
            return nil
        }
    }
}
