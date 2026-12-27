import Foundation

/// What an option is set to, written in options.txt as "on", "off", "game" or a number (0: no limit).
enum OptionValue: Equatable, CustomStringConvertible {
    case on, off
    /// The game does as it would alone.
    case game
    case number(Int)

    var description: String {
        switch self {
        case .on: "on"
        case .off: "off"
        case .game: "game"
        case .number(let number): String(number)
        }
    }
}
