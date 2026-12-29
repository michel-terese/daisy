import Compression
import CryptoKit
import Darwin
import Foundation

/// Writes a package as `pkgbuild --large-payload --compression latest` does, in one pass and straight to its place: that one
/// writes the content twice, and spends an hour on 128 GB that hardly get smaller. The content is cut in blocks of 16 MB,
/// each compressed (xz) or, when that gains little, stored as it is, on all the cores at the same time.
nonisolated struct PackageWriter {
    private struct Block: Sendable {
        let index: Int
        let length: Int
        let data: Data
        /// The parts of files in it, in order: which file, its sum, its length.
        let sums: [(file: Int, sum: UInt32, length: Int)]
    }
    private struct Stored {
        let name: String
        let offset: Int64
        let length: Int64
        let digest: String
    }

    private static let blockLength = 16 << 20
    /// The table of contents, filled with spaces to this length: what comes after it has its place before it is known.
    private static let tableLength = 8192
    private static let headerLength = 28

    let content: PackageContent

    /// - Parameters:
    ///   - others: the package's own files, made once the content is written, from the sums of the files.
    ///   - progress: the part that is written.
    @concurrent func write(to output: URL, progress: @escaping @Sendable (Double) -> Void, others: @Sendable ([Int: UInt32]) async throws -> [(name: String, data: Data)]) async throws {
        guard FileManager.default.createFile(atPath: output.path, contents: nil) else { throw CocoaError(.fileWriteUnknown, userInfo: [NSFilePathErrorKey: output.path]) }
        let file = try FileHandle(forWritingTo: output)
        defer { try? file.close() }
        // header, table (stored in a zlib stream: 11 bytes more), then the heap, which starts with the table's digest
        let heap = Int64(Self.headerLength + Self.tableLength + 11)
        try file.write(contentsOf: Data(count: Int(heap) + 20))
        var place: Int64 = 20, stored: [Stored] = []

        let start = place
        var digest = Insecure.SHA1(), sums: [Int: FileChecksum] = [:]
        func put(_ data: Data) throws {
            digest.update(data: data)
            try file.write(contentsOf: data)
            place += Int64(data.count)
        }
        try put(Data("pbzx".utf8) + Self.big(UInt64(Self.blockLength)))
        let count = Int((content.length + Int64(Self.blockLength) - 1) / Int64(Self.blockLength))
        let atOnce = ProcessInfo.processInfo.activeProcessorCount
        try await withThrowingTaskGroup(of: Block.self) { group in
            var ready: [Int: Block] = [:], next = 0
            func add() {
                guard next < count else { return }
                let index = next
                group.addTask { try await block(index) }
                next += 1
            }
            for _ in 0..<min(count, atOnce + 4) { add() }
            for index in 0..<count {
                while ready[index] == nil { if let block = try await group.next() { ready[block.index] = block } }
                try Task.checkCancellation()
                guard let block = ready.removeValue(forKey: index) else { return }
                try put(Self.big(UInt64(block.length)) + Self.big(UInt64(block.data.count)))
                try put(block.data)
                for part in block.sums { sums[part.file, default: FileChecksum()].append(part.sum, length: part.length) }
                progress(Double(index + 1) / Double(count))
                add()
            }
        }
        stored.append(Stored(name: "LargeSegmentedPayload", offset: start, length: place - start, digest: Self.hex(digest.finalize())))
        for (name, data) in try await others(sums.mapValues(\.value)) {
            stored.append(Stored(name: name, offset: place, length: Int64(data.count), digest: Self.hex(Insecure.SHA1.hash(data: data))))
            try file.write(contentsOf: data)
            place += Int64(data.count)
        }
        let table = Self.table(stored)
        var header = Data("xar!".utf8) + Self.big(UInt16(Self.headerLength)) + Self.big(UInt16(1))
        header += Self.big(UInt64(table.count)) + Self.big(UInt64(Self.tableLength)) + Self.big(UInt32(1))
        try file.seek(toOffset: 0)
        try file.write(contentsOf: header + table + Data(Insecure.SHA1.hash(data: table)))
        try file.synchronize()
    }

    @concurrent private func block(_ index: Int) async throws -> Block {
        try Task.checkCancellation()
        let start = Int64(index) * Int64(Self.blockLength), length = Int(min(Int64(Self.blockLength), content.length - start))
        var data = Data(count: length), sums: [(file: Int, sum: UInt32, length: Int)] = []
        // the first piece that ends after the block's start
        var low = 0, high = content.pieces.count
        while low < high {
            let middle = (low + high) / 2, piece = content.pieces[middle]
            if piece.start + piece.length <= start { low = middle + 1 } else { high = middle }
        }
        try data.withUnsafeMutableBytes { bytes in
            for piece in content.pieces[low...] {
                guard piece.start < start + Int64(length) else { break }
                let from = max(piece.start, start), end = min(piece.start + piece.length, start + Int64(length))
                let part = UnsafeMutableRawBufferPointer(rebasing: bytes[Int(from - start)..<Int(end - start)])
                switch piece.source {
                case .bytes(let own):
                    own.dropFirst(Int(from - piece.start)).prefix(part.count).withUnsafeBytes { part.copyMemory(from: $0) }
                case .file(let file, let offset):
                    try Self.read(content.items[file].path, at: offset + from - piece.start, into: part)
                    sums.append((file, FileChecksum.part(UnsafeRawBufferPointer(part)), part.count))
                }
            }
        }
        return Block(index: index, length: length, data: Self.compressed(data) ?? data, sums: sums)
    }

    private static func read(_ path: String, at offset: Int64, into part: UnsafeMutableRawBufferPointer) throws {
        let file = open(path, O_RDONLY)
        guard file >= 0 else { throw CocoaError(.fileReadUnknown, userInfo: [NSFilePathErrorKey: path]) }
        defer { close(file) }
        var done = 0
        while done < part.count {
            let read = pread(file, part.baseAddress?.advanced(by: done), part.count - done, off_t(offset) + off_t(done))
            // 0: the file is shorter than when the content was listed
            guard read > 0 else { throw CocoaError(.fileReadCorruptFile, userInfo: [NSFilePathErrorKey: path]) }
            done += read
        }
    }

    /// Nil when little is gained: a game's own archives are compressed already. A fast try on a few places tells.
    private static func compressed(_ data: Data) -> Data? {
        data.withUnsafeBytes { bytes -> Data? in
            func compress(_ part: UnsafeRawBufferPointer, _ algorithm: compression_algorithm) -> Data? {
                guard let source = part.bindMemory(to: UInt8.self).baseAddress else { return nil }
                var result = Data(count: part.count)
                let size = result.withUnsafeMutableBytes { buffer in
                    buffer.bindMemory(to: UInt8.self).baseAddress.map { compression_encode_buffer($0, buffer.count, source, part.count, nil, algorithm) } ?? 0
                }
                return size == 0 ? nil : result.prefix(size)
            }
            let sample = 64 << 10, places = 8
            if bytes.count > sample * places {
                var tried = 0
                for place in 0..<places {
                    let from = (bytes.count - sample) / (places - 1) * place
                    tried += compress(UnsafeRawBufferPointer(rebasing: bytes[from..<from + sample]), COMPRESSION_LZFSE)?.count ?? sample
                }
                if tried > sample * places * 9 / 10 { return nil }
            }
            return compress(bytes, COMPRESSION_LZMA)
        }
    }

    private static func table(_ files: [Stored]) -> Data {
        var text = """
        <?xml version="1.0" encoding="UTF-8"?>
        <xar><toc><checksum style="sha1"><size>20</size><offset>0</offset></checksum>
        """
        for (index, file) in files.enumerated() {
            text += """

            <file id="\(index + 1)"><name>\(file.name)</name><type>file</type><mode>0644</mode><data>\
            <archived-checksum style="sha1">\(file.digest)</archived-checksum><extracted-checksum style="sha1">\(file.digest)</extracted-checksum>\
            <encoding style="application/octet-stream"/><size>\(file.length)</size><offset>\(file.offset)</offset><length>\(file.length)</length></data></file>
            """
        }
        text += "\n</toc>"
        let end = "</xar>\n"
        text += String(repeating: " ", count: tableLength - text.utf8.count - end.utf8.count) + end
        let bytes = Data(text.utf8), length = UInt16(bytes.count)
        var a: UInt32 = 1, b: UInt32 = 0
        for byte in bytes { a = (a + UInt32(byte)) % 65521; b = (b + a) % 65521 }
        let block = Data([0x78, 0x01, 0x01, UInt8(length & 255), UInt8(length >> 8), UInt8(~length & 255), UInt8(~length >> 8)])
        return block + bytes + big(b << 16 | a)
    }

    private static func big<T: FixedWidthInteger>(_ value: T) -> Data { withUnsafeBytes(of: value.bigEndian) { Data($0) } }
    private static func hex(_ digest: Insecure.SHA1Digest) -> String { digest.map { ($0 < 16 ? "0" : "") + String($0, radix: 16) }.joined() }
}
