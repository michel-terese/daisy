import Foundation

/// The checksum of a file in a package's list, the one of `cksum`. Parts of a file are summed at the same time, then joined.
nonisolated struct FileChecksum {
    private static let polynomial: UInt32 = 0x04C1_1DB7
    /// `tables[n][b]`: what the byte b gives when n more bytes follow it.
    private static let tables: [UInt32] = {
        var tables = [UInt32](repeating: 0, count: 8 * 256)
        for byte in 0..<256 {
            var sum = UInt32(byte) << 24
            for _ in 0..<8 { sum = sum & 0x8000_0000 == 0 ? sum << 1 : sum << 1 ^ polynomial }
            tables[byte] = sum
        }
        for n in 1..<8 {
            for byte in 0..<256 {
                let sum = tables[(n - 1) * 256 + byte]
                tables[n * 256 + byte] = sum << 8 ^ tables[Int(sum >> 24)]
            }
        }
        return tables
    }()

    private var sum: UInt32 = 0
    private var length: Int64 = 0

    static func part(_ bytes: UnsafeRawBufferPointer) -> UInt32 {
        tables.withUnsafeBufferPointer { t in
            var sum: UInt32 = 0, i = 0
            while i + 8 <= bytes.count {
                let a = sum ^ UInt32(bigEndian: bytes.loadUnaligned(fromByteOffset: i, as: UInt32.self))
                let b = UInt32(bigEndian: bytes.loadUnaligned(fromByteOffset: i + 4, as: UInt32.self))
                sum = t[1792 + Int(a >> 24)] ^ t[1536 + Int(a >> 16 & 255)] ^ t[1280 + Int(a >> 8 & 255)] ^ t[1024 + Int(a & 255)]
                    ^ t[768 + Int(b >> 24)] ^ t[512 + Int(b >> 16 & 255)] ^ t[256 + Int(b >> 8 & 255)] ^ t[Int(b & 255)]
                i += 8
            }
            while i < bytes.count { sum = sum << 8 ^ t[Int(sum >> 24) ^ Int(bytes[i])]; i += 1 }
            return sum
        }
    }

    mutating func append(_ part: UInt32, length: Int) {
        sum = Self.shift(sum, by: Int64(length)) ^ part
        self.length += Int64(length)
    }

    var value: UInt32 {
        var bytes: [UInt8] = [], rest = length
        while rest > 0 { bytes.append(UInt8(rest & 255)); rest >>= 8 }
        return ~(Self.shift(sum, by: Int64(bytes.count)) ^ bytes.withUnsafeBytes(Self.part))
    }

    /// `sum` after that many zero bytes: a product by x^(8 * bytes) modulo the polynomial.
    private static func shift(_ sum: UInt32, by bytes: Int64) -> UInt32 {
        var result = sum, power: UInt32 = 1 << 8, rest = bytes
        while rest > 0 {
            if rest & 1 == 1 { result = product(result, power) }
            power = product(power, power)
            rest >>= 1
        }
        return result
    }

    private static func product(_ a: UInt32, _ b: UInt32) -> UInt32 {
        var result: UInt32 = 0
        for bit in stride(from: 31, through: 0, by: -1) {
            result = result & 0x8000_0000 == 0 ? result << 1 : result << 1 ^ polynomial
            if b >> UInt32(bit) & 1 == 1 { result ^= a }
        }
        return result
    }
}
