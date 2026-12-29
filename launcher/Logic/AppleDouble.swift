import Foundation

/// Extended attributes as a file of their own ("._name"), in the format of `copyfile(3)`.
nonisolated enum AppleDouble {
    static func data(names: [String], values: [Data]) -> Data {
        func big<T: FixedWidthInteger>(_ value: T) -> Data { withUnsafeBytes(of: value.bigEndian) { Data($0) } }
        // each attribute: where its value is, its length, flags, the length of its name, the name; on 4 bytes
        func size(_ name: String) -> Int { (11 + name.utf8.count + 1 + 3) & ~3 }
        let first = 120 + names.map(size).reduce(0, +), length = values.map(\.count).reduce(0, +), end = first + length
        var data = big(UInt32(0x0005_1607)) + big(UInt32(0x0002_0000)) + Data("Mac OS X        ".utf8) + big(UInt16(2))
        data += big(UInt32(9)) + big(UInt32(50)) + big(UInt32(end - 50))      // Finder information, with the attributes
        data += big(UInt32(2)) + big(UInt32(end)) + big(UInt32(0))            // no resource fork
        data += Data(count: 34)
        data += Data("ATTR".utf8) + big(UInt32(0)) + big(UInt32(end)) + big(UInt32(first)) + big(UInt32(length)) + Data(count: 12)
        data += big(UInt16(0)) + big(UInt16(names.count))
        var place = first
        for (name, value) in zip(names, values) {
            let start = data.count
            data += big(UInt32(place)) + big(UInt32(value.count)) + big(UInt16(0)) + big(UInt8(name.utf8.count + 1)) + Data(name.utf8) + Data(count: 1)
            data += Data(count: size(name) - (data.count - start))
            place += value.count
        }
        return values.reduce(data, +)
    }
}
