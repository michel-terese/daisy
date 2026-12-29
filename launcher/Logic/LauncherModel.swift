import Foundation
import Observation

/// The choices shown in the window, and what its buttons do.
@Observable @MainActor
final class LauncherModel {
    let game: GameDescription
    let title: String
    let folder: GameFolder
    let language: Language
    private let environment: [String: String]
    private let preferences: UserDefaults
    private let startGame: @MainActor (String) -> Int32
    private var file: OptionsFile
    var problem: String?
    var notice: String?
    var noticeTitle = ""
    /// Makes the game's installer; nil when the program's files are not in the app.
    let maker: PackageMaker?

    /// - Parameters:
    ///   - name: the app's name, which is the title: an app can hold several games, each with a title of its own.
    ///   - preferences: the app's, which the launcher and the game share.
    init(game: GameDescription, name: String, folder: GameFolder, package: InstallerPackage? = nil, language: Language = .preferred(),
         environment: [String: String] = ProcessInfo.processInfo.environment,
         preferences: UserDefaults = .standard,
         startGame: @escaping @MainActor (String) -> Int32 = GameStarter.start) {
        self.game = game
        title = name
        self.folder = folder
        maker = package.map { PackageMaker(package: $0) }
        self.language = language
        self.environment = environment
        self.startGame = startGame
        self.preferences = preferences
        file = folder.readOptions(game.options)
        for option in game.options {
            guard let key = option.offPreference, preferences.object(forKey: key) != nil else { continue }
            file.values[option.id] = preferences.bool(forKey: key) ? .off : .on
        }
    }

    var texts: Texts { Texts(language: language) }
    var mainOptions: [GameOption] { game.options.filter { !$0.isAdvanced } }
    var advancedOptions: [GameOption] { game.options.filter(\.isAdvanced) }
    /// The folder of the saves, when the description names it.
    var saves: URL? { game.saves.map(folder.saves) }
    var hasSaves: Bool { saves.map { FileManager.default.fileExists(atPath: $0.path) } ?? false }
    var hasLog: Bool { folder.lastLog != nil }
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
        guard maker?.isRunning != true, save() else { return }
        let error = startGame(folder.executable.path)
        if error != 0 { problem = texts.notStarted(String(cString: strerror(error))) }
    }

    @discardableResult
    func save() -> Bool {
        do {
            try folder.write(file, options: game.options)
            for option in game.options {
                guard let key = option.offPreference else { continue }
                preferences.set(value(of: option) == .off, forKey: key)
            }
            preferences.synchronize()   // this process becomes the game at once
            return true
        } catch {
            problem = texts.notWritten(error.localizedDescription)
            return false
        }
    }

    /// Replaces the game's saves with those of a folder the user chose, and says where the former ones are.
    func importSaves(from choice: Result<URL, any Error>) {
        guard let path = game.saves, let saves else { return }
        do {
            let chosen = try choice.get()
            let opened = chosen.startAccessingSecurityScopedResource()
            defer { if opened { chosen.stopAccessingSecurityScopedResource() } }
            guard let (source, place) = folder.savesToImport(in: chosen, saves: path, saveFiles: game.saveFiles) else {
                problem = texts.noSaves(in: chosen.lastPathComponent)
                return
            }
            guard source.resolvingSymlinksInPath().path != place.resolvingSymlinksInPath().path else {
                problem = texts.alreadyTheSaves
                return
            }
            // kept from the saves' own folder down, so that the folder it is kept in can be imported in turn
            let inside = place.pathComponents.dropFirst(saves.pathComponents.count - 1).joined(separator: "/")
            noticeTitle = texts.importDone
            notice = texts.imported(former: try folder.importSaves(from: source, to: place, named: inside)?.path)
        } catch {
            problem = texts.notImported(error.localizedDescription)
        }
    }

    /// Makes the installer in the folder the user chose. The choices of the window go in it.
    func makeInstaller(in choice: Result<URL, any Error>) async {
        guard let maker, save() else { return }
        do {
            let place = try choice.get()
            let opened = place.startAccessingSecurityScopedResource()
            defer { if opened { place.stopAccessingSecurityScopedResource() } }
            guard let file = try await maker.make(in: place) else { return }
            noticeTitle = texts.installerDone
            notice = texts.installerMade(file.lastPathComponent, in: place.path)
        } catch let failure as InstallerPackage.Failure {
            problem = texts.installerNotMade(failure)
        } catch {
            problem = texts.installerNotMade(.tool(error.localizedDescription))
        }
    }
}
