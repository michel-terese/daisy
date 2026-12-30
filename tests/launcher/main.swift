// The launcher's logic (launcher/Logic), without its window. run.sh builds and runs this.
// main <daisy-game.json> <work folder>                    the checks
// main <daisy-game.json> --read <options.txt> <cpus>      what the launcher reads there, for the comparison with the game
import Foundation

let arguments = CommandLine.arguments
let description = URL(filePath: arguments[1])

if arguments.count == 5, arguments[2] == "--read" {
    let game = try GameDescription.load(from: description, processorCount: Int(arguments[4]) ?? 1)
    let file = OptionsFile(text: try String(contentsOf: URL(filePath: arguments[3]), encoding: .utf8), options: game.options)
    for option in game.options { print("\(option.id)=\(file.values[option.id] ?? option.defaultValue)") }
    exit(0)
}

// main <daisy-game.json> --general                        the general options, which name no saves
if arguments.count == 3, arguments[2] == "--general" {
    let game = try GameDescription.load(from: description, processorCount: 10)
    let place = GameFolder(app: URL(filePath: "/nowhere/x.app"), executableName: "x", home: URL(filePath: "/a"), containerHome: URL(filePath: "/c"))
    let model = LauncherModel(game: game, name: "An app", folder: place, environment: [:]) { _ in 0 }
    let cores = game.options.first { $0.id == "cores" }
    let passed = model.title == "An app" && model.saves == nil && !model.hasSaves
        && cores?.defaultValue == .number(10) && cores?.value(from: "1") == .number(1) && model.hasDefaults && model.advancedOptions.map(\.id) == ["log"]
    exit(passed ? 0 : 1)
}

// main <daisy-game.json> --preference <work folder>       the switch the game keeps itself (full screen)
if arguments.count == 4, arguments[2] == "--preference" {
    let game = try GameDescription.load(from: description, processorCount: 10)
    let work = URL(filePath: arguments[3], directoryHint: .isDirectory), key = "DAISYWindowed", suite = "daisy.launcher.test"
    try? FileManager.default.removeItem(at: work)
    try FileManager.default.createDirectory(at: work, withIntermediateDirectories: true)
    let place = GameFolder(app: work.appending(path: "x.app"), executableName: "x", home: work, containerHome: work)
    let kept = UserDefaults(suiteName: suite)!
    kept.removePersistentDomain(forName: suite)
    func model(_ environment: [String: String] = [:]) -> LauncherModel {
        LauncherModel(game: game, name: "x", folder: place, environment: environment, preferences: kept) { _ in 0 }
    }
    let option = game.options.first { $0.id == "fullscreen" }!
    var results: [Bool] = []
    let first = model()
    results.append(first.value(of: option) == .on && first.hasDefaults && first.mainOptions.map(\.id) == ["cores", "fps", "fullscreen"])
    first.set(.off, for: option); first.play()
    results.append(kept.bool(forKey: key) && first.problem == nil)
    results.append(try !String(contentsOf: place.optionsFile, encoding: .utf8).contains("fullscreen"))
    results.append(model().value(of: option) == .off)
    kept.set(false, forKey: key)                                        // as the shortcut does in the game
    try Data("fullscreen=off\n".utf8).write(to: place.optionsFile)      // not read there
    results.append(model().value(of: option) == .on)
    kept.set(true, forKey: key)
    let last = model(); last.restoreDefaults(); last.play()
    results.append(!kept.bool(forKey: key))
    results.append(model(["PE2_WINDOWED": "1"]).deciding(option) == "PE2_WINDOWED")
    kept.removePersistentDomain(forName: suite)
    print("preference: \(results)")
    exit(results.allSatisfy { $0 } ? 0 : 1)
}

var failed = 0
func check(_ condition: Bool, _ what: String) {
    print(condition ? "ok  " : "FAIL", what)
    if !condition { failed += 1 }
}

let work = URL(filePath: arguments[2], directoryHint: .isDirectory)
let game = try GameDescription.load(from: description, processorCount: 16)
let small = try GameDescription.load(from: description, processorCount: 8)
func option(_ id: String, in game: GameDescription = game) -> GameOption { game.options.first { $0.id == id }! }

check(option("cores").defaultValue == .number(12), "cores: 12 by default")
check(option("cores", in: small).defaultValue == .number(8), "cores: all of them on a Mac with fewer")
check(option("cores").warning(for: .number(11)) != nil && option("cores").warning(for: .number(12)) == nil, "cores: a warning below 12 only")
check(option("fps").value(from: "0") == .number(0) && option("fps").value(from: "20") == .number(30) && option("fps").value(from: "500") == .number(120), "fps: no limit, and the bounds")
check(option("cores").value(from: "0") == .number(4) && option("cores").value(from: "game") == nil, "cores: no \"no limit\", no \"game\"")
check(["", "-5", "+5", " 5", "5 ", "0x10", "٣٠", "99999999999999999999"].allSatisfy { option("fps").value(from: $0) == nil }, "fps: what is not a number")
check(option("slow_key").kind == .key && option("slow_key").defaultValue == .number(100), "a key: its code")
check(option("slow_key").value(from: "0") == .number(0) && option("slow_key").value(from: "200") == .number(127) && ["", "-1", "F8", "game"].allSatisfy { option("slow_key").value(from: $0) == nil }, "a key: A is the first one, and what is not a code")
check(GameKey(code: 100).name == "F8" && GameKey(code: 49).name == "␣" && !GameKey(code: 18).name.isEmpty && GameKey(code: 0).isUsable && !GameKey(code: 53).isUsable, "a key: its name, and Escape is left to the game")
check(option("loading").value(from: "on") == .on && option("loading").value(from: "1") == nil, "a switch is on or off")

// a game's folder: beside the app, named with ~, named in full
let app = work.appending(path: "Essai.app", directoryHint: .isDirectory)
let resources = app.appending(path: "Contents/Resources", directoryHint: .isDirectory)
try? FileManager.default.removeItem(at: work)
try FileManager.default.createDirectory(at: resources, withIntermediateDirectories: true)
func folder() -> GameFolder { GameFolder(app: app, executableName: "Essai", home: URL(filePath: "/Users/a"), containerHome: URL(filePath: "/c")) }
check(folder().root.standardizedFileURL.path == work.standardizedFileURL.path, "the folder is the app's when nothing names it")
let beside = folder()
try Data("~/Library/x y\n".utf8).write(to: resources.appending(path: "daisy-root"))
check(folder().root.path == "/Users/a/Library/x y" && folder().lastLog == nil, "a folder in the home, no log yet")
try Data("/Volumes/D/x\n".utf8).write(to: resources.appending(path: "daisy-root"))
check(folder().root.path == "/Volumes/D/x", "a folder elsewhere")

// the logs: in the container, one for each program of the app
let container = work.appending(path: "container", directoryHint: .isDirectory), logs = container.appending(path: "Library/Logs/DAISY")
let programs = app.appending(path: "Contents/MacOS")
let logged = GameFolder(app: app, executableName: "Essai", home: URL(filePath: "/Users/a"), containerHome: container)
for folder in [logs, programs] { try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true) }
for program in ["Essai", "second.exe"] { try Data().write(to: programs.appending(path: program)) }
func log(_ program: String, at time: Double) throws {
    let file = logs.appending(path: "\(program).log")
    try Data("x".utf8).write(to: file)
    try FileManager.default.setAttributes([.modificationDate: Date(timeIntervalSince1970: time)], ofItemAtPath: file.path)
}
try log("other app", at: 900)
check(logged.lastLog == nil, "the log of another app is not this one's")
try log("Essai", at: 100)
check(logged.lastLog?.lastPathComponent == "Essai.log", "the log of the first game")
try log("second.exe", at: 200)
check(logged.lastLog?.lastPathComponent == "second.exe.log", "the log of the other game, which ran last")
try log("Essai", at: 300)
check(logged.lastLog?.lastPathComponent == "Essai.log", "the first game's again")

// the model: choices are written, then the game starts
var started: [String] = []
func model(_ environment: [String: String] = [:], in place: GameFolder = beside, result: Int32 = 0) -> LauncherModel {
    LauncherModel(game: game, name: "Essai", folder: place, language: .french, environment: environment) { started.append($0); return result }
}
let first = model()
check(first.title == "Essai", "the title is the app's name, not the one of its first game")
check(first.hasDefaults && !first.hidesLauncher && !first.hasSaves, "the first time: defaults")
first.set(.number(10), for: option("cores")); first.set(.number(90), for: option("fps")); first.set(.off, for: option("gpu")); first.set(.number(3), for: option("loading"))
first.hidesLauncher = true
check(first.value(of: option("loading")) == .on, "a value of another kind is not taken")
first.play()
check(started == [beside.executable.path] && first.problem == nil, "Play starts the game")
let text = try String(contentsOf: beside.optionsFile, encoding: .utf8)
check(text == "launcher=off\ncores=10\nfps=90\nlogos=on\nloading=on\ngalaxy=on\nslow_key=100\nslow=50\nslow_stays=off\ngpu=off\nlog=off\n", "what is written")
let second = model()
check(second.value(of: option("cores")) == .number(10) && second.hidesLauncher && !second.hasDefaults, "the choices come back")
second.restoreDefaults()
check(second.hasDefaults && second.hidesLauncher, "Defaults: the options, not the window's box")
check(model(["DAISY_CPUS": "8"]).deciding(option("cores")) == "DAISY_CPUS" && model().deciding(option("cores")) == nil, "a variable of the environment decides")
let refused = model(result: ENOENT); refused.play()
check(refused.problem?.contains("lancé") == true, "a game that does not start is told")
started = []
let nowhere = model(in: folder()); nowhere.play()
check(started.isEmpty && nowhere.problem?.contains("enregistrés") == true, "choices that cannot be written are told, the game is not started")

// the saves
let files = FileManager.default
let saves = beside.saves(game.saves!)
let name = saves.lastPathComponent
let file = "users/1/Uncharted4/saves/P.save"
func write(_ text: String, in folder: URL, file: String = file) throws {
    let url = folder.appending(path: file)
    try files.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
    try Data(text.utf8).write(to: url)
}
func saved(in folder: URL = saves) -> String? { try? String(contentsOf: folder.appending(path: file), encoding: .utf8) }
func aside() throws -> [String] { try files.contentsOfDirectory(atPath: work.path).filter { $0.hasPrefix("Saves before import") } }
func importing(_ chosen: URL) -> LauncherModel { let m = model(); m.importSaves(from: .success(chosen)); return m }
let backup = work.appending(path: "backup", directoryHint: .isDirectory)
try write("one", in: backup.appending(path: name))
try write("other", in: backup, file: "Other/file")
let into = importing(backup)
check(into.problem == nil && into.notice != nil && saved() == "one" && into.hasSaves, "saves are imported where there were none")
check(try aside().isEmpty && !files.fileExists(atPath: saves.deletingLastPathComponent().appending(path: "Other").path), "only the saves are taken")
try write("two", in: backup.appending(path: name))
try write("kept", in: saves.deletingLastPathComponent(), file: "Cache/x")
let again = importing(backup.appending(path: name, directoryHint: .isDirectory))
let kept = try aside()
check(again.problem == nil && saved() == "two" && kept.count == 1, "the folder itself can be chosen")
check(kept.first.map { saved(in: work.appending(path: $0).appending(path: name)) == "one" && again.notice?.contains($0) == true } == true, "the former saves are kept, and it says where")
check(files.fileExists(atPath: saves.deletingLastPathComponent().appending(path: "Cache/x").path) && saved(in: backup.appending(path: name)) == "two", "what is beside the saves, and the chosen folder, are left as they were")
// a copy of any folder of the chain, under any name: it goes to its own place, and what is beside it stays
let levels = ["users", "users/1", "users/1/Uncharted4", "users/1/Uncharted4/saves"]
for (number, level) in levels.enumerated() {
    let copy = work.appending(path: "copy \(number)", directoryHint: .isDirectory)
    try write("three \(number)", in: copy, file: String(file.dropFirst(level.count + 1)))
    try write("settings", in: saves, file: "users/1/settings.cfg")
    let before = saved(), known = try Set(aside())
    try await Task.sleep(for: .seconds(1.1))   // the folder of the former saves has the time in its name
    let imported = importing(copy), new = try Set(aside()).subtracting(known)
    check(imported.problem == nil && saved() == "three \(number)" && new.count == 1 && saved(in: work.appending(path: new.first ?? "").appending(path: name)) == before, "a copy of \(level) goes to its place")
    check(files.fileExists(atPath: saves.appending(path: "users/1/settings.cfg").path) == (number > 1), "what is beside \(level) stays")
}
let back = try aside().sorted().last!, latest = saved()
try await Task.sleep(for: .seconds(1.1))
check(importing(work.appending(path: back, directoryHint: .isDirectory)).problem == nil && saved() == "three 2" && latest == "three 3", "the former saves can be imported back")
try write("two", in: saves)
let settled = try aside()
let empty = work.appending(path: "empty", directoryHint: .isDirectory)
try write("", in: empty.appending(path: name), file: "users/.DS_Store")
let unrelated = importing(backup.appending(path: "Other")), hollow = importing(empty), own = importing(saves), deep = importing(saves.appending(path: levels[3])), above = importing(saves.deletingLastPathComponent())
check([unrelated, hollow, own, deep, above].allSatisfy { $0.problem != nil && $0.notice == nil }, "refused: another folder, one without a file, the saves in use")
try files.setAttributes([.posixPermissions: 0], ofItemAtPath: backup.appending(path: name).appending(path: file).path)
let unreadable = importing(backup)
check(unreadable.problem != nil && unreadable.notice == nil, "saves that cannot be read are told")
check(try saved() == "two" && aside().sorted() == settled.sorted() && files.contentsOfDirectory(atPath: saves.deletingLastPathComponent().path).sorted() == ["Cache", name], "after a refusal nothing has changed")
check(Language.preferred(["fr-CA"]) == .french && Language.preferred(["de"]) == .english && Language.preferred([]) == .english, "French, English for the others")
print(failed == 0 ? "launcher: all passed" : "launcher: \(failed) failed")
exit(failed == 0 ? 0 : 1)
