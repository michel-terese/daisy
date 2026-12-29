import CoreServices
import Foundation

/// The installer (.pkg) of a converted game: its app, with the program's files in it, and a copy of its DAISY folder
/// (saves, choices, shaders met). `PackageWriter` makes it where the user wants it, so neither DAISY nor Xcode is needed.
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

    /// Some room more than the content, for the package's own lists and for the Mac.
    static func room(for size: Int64) -> Int64 { size + size / 50 + 500_000_000 }

    static func check(size: Int64, place: URL) throws {
        let values = try place.resourceValues(forKeys: [.volumeAvailableCapacityKey, .volumeAvailableCapacityForImportantUsageKey, .volumeMaximumFileSizeKey])
        let largest = Int64(values.volumeMaximumFileSize ?? .max), needed = room(for: size)
        if largest > 0, largest < size { throw Failure.filesTooSmall(place: place) }
        // the second is 0 on a volume that is not the Mac's own
        let free = max(Int64(values.volumeAvailableCapacity ?? 0), values.volumeAvailableCapacityForImportantUsage ?? 0)
        if free < needed { throw Failure.noRoom(place: place, needed: needed, available: free) }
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

    /// `tar`'s arguments for the scripts' archive, in the format the installer reads.
    static func scriptsArguments(scripts: URL, archive: URL) -> [String] {
        ["-czf", archive.path, "--format", "odc", "--no-xattrs", "--no-mac-metadata", "--uid", "0", "--gid", "0", "-C", scripts.path, "."]
    }

    /// The package's description, as `pkgbuild` writes it. The app is the package's root, not a component in it: the
    /// installer would else put it where it finds another copy.
    func information(files: Int, size: Int64) -> String {
        func quoted(_ text: String) -> String {
            text.replacing("&", with: "&amp;").replacing("<", with: "&lt;").replacing(">", with: "&gt;").replacing("\"", with: "&quot;")
        }
        return """
        <?xml version="1.0" encoding="utf-8"?>
        <pkg-info overwrite-permissions="true" relocatable="false" identifier="\(quoted(identifier)).installer" postinstall-action="none" version="1" format-version="2" install-location="/Applications/\(quoted(app.lastPathComponent))" auth="root" minimumSystemVersion="12.0">
            <payload large-segmented="true" numberOfFiles="\(files)" installKBytes="\(size / 1024)"/>
            <bundle-version/>
            <upgrade-bundle/>
            <update-bundle/>
            <atomic-update-bundle/>
            <strict-identifier/>
            <relocate/>
            <scripts>
                <preinstall file="./preinstall" timeout="600"/>
                <postinstall file="./postinstall" timeout="600"/>
            </scripts>
        </pkg-info>
        """
    }
}
