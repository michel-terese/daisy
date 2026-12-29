import CoreServices
import Foundation

/// The installer (.pkg) of a converted game: its app, with the program's files in it, and a copy of its DAISY folder
/// (saves, choices, shaders met). macOS makes it with its own `pkgbuild`, so neither DAISY nor Xcode is needed.
///
/// `pkgbuild` first writes the whole content in the temporary folder, whatever it is told, then the package: each place
/// needs room for the game.
struct InstallerPackage {
    enum Failure: Error, Equatable {
        case noRoom(place: URL, needed: Int64, available: Int64)
        case filesTooSmall(place: URL)
        case tool(String)
    }

    let app: URL
    let folder: URL
    let title: String
    let identifier: String

    /// Nil when the program keeps its files outside the app: the app alone would not be the game.
    init?(app: URL, folder: URL, title: String, identifier: String) {
        guard FileManager.default.fileExists(atPath: app.appending(path: "Contents/Resources/drive_c").path) else { return nil }
        self.app = app
        self.folder = folder
        self.title = title
        self.identifier = identifier
    }

    /// The first free name for the package: one made before is never replaced.
    func file(in place: URL) -> URL {
        let name = title.replacing("/", with: "-").replacing(":", with: "-")
        var file = place.appending(path: "\(name).pkg"), number = 2
        while FileManager.default.fileExists(atPath: file.path) {
            file = place.appending(path: "\(name) \(number).pkg")
            number += 1
        }
        return file
    }

    nonisolated static func size(of folder: URL) -> Int64 {
        let keys: Set<URLResourceKey> = [.isRegularFileKey, .fileSizeKey]
        let files = FileManager.default.enumerator(at: folder, includingPropertiesForKeys: Array(keys))
        var size: Int64 = 0
        while let file = files?.nextObject() as? URL {
            guard let values = try? file.resourceValues(forKeys: keys), values.isRegularFile == true else { continue }
            size += Int64(values.fileSize ?? 0)
        }
        return size
    }

    /// Some room more than the content, for the package's own lists and for the Mac.
    static func room(for size: Int64) -> Int64 { size + size / 50 + 500_000_000 }

    static func check(size: Int64, temporary: URL, place: URL) throws {
        let keys: Set<URLResourceKey> = [.volumeAvailableCapacityKey, .volumeAvailableCapacityForImportantUsageKey, .volumeMaximumFileSizeKey]
        func values(_ url: URL) throws -> (free: Int64, largest: Int64) {
            let values = try url.resourceValues(forKeys: keys)
            // the second is 0 on a volume that is not the Mac's own
            return (max(Int64(values.volumeAvailableCapacity ?? 0), values.volumeAvailableCapacityForImportantUsage ?? 0),
                    Int64(values.volumeMaximumFileSize ?? .max))
        }
        func device(_ url: URL) throws -> Int? {
            try FileManager.default.attributesOfItem(atPath: url.path)[.systemNumber] as? Int
        }
        let room = room(for: size), target = try values(place)
        if target.largest > 0, target.largest < size { throw Failure.filesTooSmall(place: place) }
        let shared = try device(temporary) == device(place)
        let needed = shared ? room * 2 : room
        if target.free < needed { throw Failure.noRoom(place: place, needed: needed, available: target.free) }
        if !shared {
            let free = try values(temporary).free
            if free < room { throw Failure.noRoom(place: temporary, needed: room, available: free) }
        }
    }

    /// The scripts' folder, but for the archive of the saves.
    func writeScripts(in scripts: URL) throws {
        try FileManager.default.createDirectory(at: scripts, withIntermediateDirectories: true)
        for (name, text) in [("preinstall", InstallerScripts.before), ("postinstall", InstallerScripts.after)] {
            let script = scripts.appending(path: name)
            try Data((text + "\n").utf8).write(to: script)
            try FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: script.path)
        }
    }

    /// `tar`'s arguments; nil when the game was never started.
    func archiveArguments(scripts: URL) -> [String]? {
        guard FileManager.default.fileExists(atPath: folder.path) else { return nil }
        return ["-czf", scripts.appending(path: InstallerScripts.archive).path, "--no-xattrs", "--no-mac-metadata", "--exclude", ".DS_Store", "-C", folder.path, "."]
    }

    /// An app made from a downloaded program carries macOS's mark for that (docs/SECURITY.md, 2): its installer does too,
    /// or it would be a way around the check macOS makes with the user.
    /// The sandbox lets an app set this mark through its URL only, not as the extended attribute it is.
    func markOrigin(of file: URL) throws {
        guard getxattr(app.path, "com.apple.quarantine", nil, 0, 0, 0) > 0 else { return }
        var file = file, values = URLResourceValues()
        values.quarantineProperties = [kLSQuarantineAgentNameKey as String: title, kLSQuarantineTypeKey as String: kLSQuarantineTypeOtherDownload as String]
        try file.setResourceValues(values)
        guard getxattr(file.path, "com.apple.quarantine", nil, 0, 0, 0) > 0 else { throw Failure.tool("com.apple.quarantine") }
    }

    /// The app is the package's root, not a component in it: the installer would else put it where it finds another copy.
    func arguments(scripts: URL, components: URL, output: URL) -> [String] {
        ["--root", app.path, "--component-plist", components.path, "--scripts", scripts.path,
         "--install-location", "/Applications/\(app.lastPathComponent)", "--identifier", "\(identifier).installer", "--version", "1",
         "--large-payload", "--min-os-version", "12.0", output.path]
    }
}
