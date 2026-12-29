import Darwin
import Foundation

/// What a package holds, as the archive (cpio) macOS's installer reads, before it is cut and compressed. The archive is not
/// made: this tells which bytes are where, so that its parts can be read at the same time.
nonisolated struct PackageContent: Sendable {
    enum Source: Sendable {
        case bytes(Data)
        case file(index: Int, offset: Int64)
    }
    struct Piece: Sendable {
        let start: Int64
        let length: Int64
        let source: Source
    }
    struct Item: Sendable {
        let path: String
        let name: String
        let mode: UInt32
        let size: Int64
        /// The sum of what is not read with the content: a link's target.
        let target: String?
    }

    /// A larger file is cut in several entries of the same name, as `pkgbuild --large-payload` does.
    static let segment: Int64 = 1 << 30

    private(set) var items: [Item] = []
    private(set) var pieces: [Piece] = []
    private(set) var length: Int64 = 0
    private(set) var fileSize: Int64 = 0
    private var entries = 0

    init(of root: URL) throws {
        try add(root.path, name: ".")
        entry("TRAILER!!!", mode: 0, size: 0)
        append(.bytes(Data(count: Int((512 - length % 512) % 512))))
    }

    private mutating func add(_ path: String, name: String) throws {
        var info = stat()
        guard lstat(path, &info) == 0 else { throw CocoaError(.fileReadUnknown, userInfo: [NSFilePathErrorKey: path]) }
        let mode = UInt32(info.st_mode)
        switch info.st_mode & S_IFMT {
        case S_IFDIR:
            items.append(Item(path: path, name: name, mode: mode, size: 0, target: nil))
            entry(name, mode: mode, size: 0)
            for child in try FileManager.default.contentsOfDirectory(atPath: path).sorted() { try add("\(path)/\(child)", name: "\(name)/\(child)") }
        case S_IFLNK:
            let target = try FileManager.default.destinationOfSymbolicLink(atPath: path)
            items.append(Item(path: path, name: name, mode: mode, size: Int64(target.utf8.count), target: target))
            entry(name, mode: mode, size: Int64(target.utf8.count))
            append(.bytes(Data(target.utf8)))
        case S_IFREG:
            let size = Int64(info.st_size)
            items.append(Item(path: path, name: name, mode: mode, size: size, target: nil))
            let index = items.count - 1
            var offset: Int64 = 0
            repeat {
                let part = min(Self.segment, size - offset)
                entry(name, mode: mode, size: part)
                if part > 0 { append(.file(index: index, offset: offset), length: part) }
                offset += part
            } while offset < size
            fileSize += size
        default: return
        }
        if name != ".", let attributes = try Self.attributes(of: path) {
            let folder = (name as NSString).deletingLastPathComponent, own = "\(folder)/._\((name as NSString).lastPathComponent)"
            items.append(Item(path: "", name: own, mode: mode, size: 0, target: nil))
            entry(own, mode: UInt32(S_IFREG) | 0o644, size: Int64(attributes.count))
            append(.bytes(attributes))
        }
    }

    /// The extended attributes of a file as the archive holds them (AppleDouble): a script's signature is one. Those macOS
    /// puts itself on this Mac's copy are left out.
    private static func attributes(of path: String) throws -> Data? {
        let size = listxattr(path, nil, 0, XATTR_NOFOLLOW)
        guard size > 0 else { return nil }
        var names = [UInt8](repeating: 0, count: size)
        let count = names.withUnsafeMutableBytes { listxattr(path, $0.baseAddress, $0.count, XATTR_NOFOLLOW) }
        let own: Set = ["com.apple.provenance", "com.apple.macl", "com.apple.quarantine", "com.apple.lastuseddate#PS"]
        let kept = names.prefix(max(0, count)).split(separator: 0).map { String(decoding: $0, as: UTF8.self) }.filter { !own.contains($0) }.sorted()
        guard !kept.isEmpty else { return nil }
        let values = try kept.map { name in
            var value = Data(count: max(0, getxattr(path, name, nil, 0, 0, XATTR_NOFOLLOW)))
            let read = value.withUnsafeMutableBytes { getxattr(path, name, $0.baseAddress, $0.count, 0, XATTR_NOFOLLOW) }
            guard read == value.count else { throw CocoaError(.fileReadUnknown, userInfo: [NSFilePathErrorKey: path]) }
            return value
        }
        return AppleDouble.data(names: kept, values: values)
    }

    private mutating func entry(_ name: String, mode: UInt32, size: Int64) {
        func octal(_ value: Int64, _ digits: Int) -> String {
            let text = String(value, radix: 8)
            return String(repeating: "0", count: max(0, digits - text.count)) + text
        }
        // magic, device, file number, mode, owner, group, links, device, date, length of the name, size
        let header = "070707" + octal(0, 6) + octal(Int64(entries & 0o777777), 6) + octal(Int64(mode), 6) + octal(0, 12) + octal(1, 6) + octal(0, 6)
            + octal(Int64(Date.now.timeIntervalSince1970), 11) + octal(Int64(name.utf8.count + 1), 6) + octal(size, 11)
        entries += 1
        append(.bytes(Data((header + name + "\0").utf8)))
    }

    private mutating func append(_ source: Source, length: Int64? = nil) {
        var length = length ?? 0
        if case .bytes(let data) = source { length = Int64(data.count) }
        guard length > 0 else { return }
        pieces.append(Piece(start: self.length, length: length, source: source))
        self.length += length
    }

    /// The package's list of files, as `mkbom -i` reads it.
    func list(sums: [Int: UInt32]) -> String {
        items.enumerated().map { index, item in
            let start = "\(item.name)\t\(String(item.mode, radix: 8))\t0/0"
            if let target = item.target {
                var sum = FileChecksum()
                sum.append(Array(target.utf8).withUnsafeBytes(FileChecksum.part), length: target.utf8.count)
                return "\(start)\t\(item.size)\t\(sum.value)\t\(target)\n"
            }
            if item.path.isEmpty { return "\(start)\t0\t0\n" }
            return item.mode & UInt32(S_IFMT) == UInt32(S_IFDIR) ? start + "\n" : "\(start)\t\(item.size)\t\(sums[index] ?? .max)\n"
        }.joined()
    }
}
