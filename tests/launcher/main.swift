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

// main <daisy-game.json> --general                        the general options, which name no title and no saves
if arguments.count == 3, arguments[2] == "--general" {
    let game = try GameDescription.load(from: description, processorCount: 10)
    let place = GameFolder(app: URL(filePath: "/nowhere/x.app"), executableName: "x", home: URL(filePath: "/a"), containerHome: URL(filePath: "/c"))
    let model = LauncherModel(game: game, name: "An app", folder: place, environment: [:]) { _ in 0 }
    let cores = game.options.first { $0.id == "cores" }
    let passed = model.title == "An app" && model.saves == nil && !model.hasSaves && model.copySaves(to: .success(URL(filePath: "/tmp"))) == nil
        && cores?.defaultValue == .number(10) && cores?.value(from: "1") == .number(1) && model.hasDefaults && model.advancedOptions.map(\.id) == ["log"]
    exit(passed ? 0 : 1)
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
check(folder().root.path == "/Users/a/Library/x y" && folder().log.path == "/c/Library/Logs/DAISY/Essai.log", "a folder in the home, the log in the container")
try Data("/Volumes/D/x\n".utf8).write(to: resources.appending(path: "daisy-root"))
check(folder().root.path == "/Volumes/D/x", "a folder elsewhere")

// the model: choices are written, then the game starts
var started: [String] = []
func model(_ environment: [String: String] = [:], in place: GameFolder = beside, result: Int32 = 0) -> LauncherModel {
    LauncherModel(game: game, name: "Essai", folder: place, language: .french, environment: environment) { started.append($0); return result }
}
let first = model()
check(first.hasDefaults && !first.hidesLauncher && !first.hasSaves, "the first time: defaults")
first.set(.number(10), for: option("cores")); first.set(.number(90), for: option("fps")); first.set(.off, for: option("gpu")); first.set(.number(3), for: option("loading"))
first.hidesLauncher = true
check(first.value(of: option("loading")) == .on, "a value of another kind is not taken")
first.play()
check(started == [beside.executable.path] && first.problem == nil, "Play starts the game")
let text = try String(contentsOf: beside.optionsFile, encoding: .utf8)
check(text == "launcher=off\ncores=10\nfps=90\nloading=on\ngalaxy=on\ngpu=off\nlog=off\n", "what is written")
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
let saves = beside.saves(game.saves!)
try FileManager.default.createDirectory(at: saves.appending(path: "users"), withIntermediateDirectories: true)
try Data("s".utf8).write(to: saves.appending(path: "users/1"))
let copies = work.appending(path: "copies", directoryHint: .isDirectory)
try FileManager.default.createDirectory(at: copies, withIntermediateDirectories: true)
let copy = try GameFolder.copySaves(from: saves, to: copies, title: game.title!, date: Date(timeIntervalSince1970: 0), timeZone: TimeZone(secondsFromGMT: 0)!)
check(copy.lastPathComponent == "UNCHARTED 4 - A Thief’s End 1970-01-01 00.00.00" && FileManager.default.fileExists(atPath: copy.appending(path: "users/1").path), "the saves are copied (\(copy.lastPathComponent))")
check((try? GameFolder.copySaves(from: saves, to: copies, title: game.title!, date: Date(timeIntervalSince1970: 0), timeZone: TimeZone(secondsFromGMT: 0)!)) == nil, "a copy replaces nothing")
check(model().copySaves(to: .success(copies)) != nil && model().hasSaves, "the button's copy")
check(Language.preferred(["fr-CA"]) == .french && Language.preferred(["de"]) == .english && Language.preferred([]) == .english, "French, English for the others")
print(failed == 0 ? "launcher: all passed" : "launcher: \(failed) failed")
exit(failed == 0 ? 0 : 1)
