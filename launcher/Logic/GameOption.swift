import Foundation

/// An option of a game, as games/games.py describes it. The game checks the values again (games/options.c) by the same rules.
struct GameOption: Decodable, Identifiable, Equatable {
    enum Kind: Equatable {
        case toggle
        case integer(range: ClosedRange<Int>, unlimited: Bool, warnBelow: Int?)
        /// A key of the keyboard, by its Mac code.
        case key
    }

    let id: String
    let kind: Kind
    let defaultValue: OptionValue
    let variables: [String]
    let isAdvanced: Bool
    let label: LocalizedText
    let help: LocalizedText
    let warning: LocalizedText?
    /// A switch the game keeps itself, because it can be changed while it runs: a preference of the app, true when the
    /// switch is off. It is not in options.txt, so that there is one choice, not two.
    let offPreference: String?

    private enum CodingKeys: String, CodingKey {
        case id, type, variables, min, max, unlimited, advanced, label, help, warning
        case defaultValue = "default", warnBelow = "warn_below", offPreference = "off_preference"
    }

    /// The number of processors is passed by the decoder, so that a test can choose it.
    static let processorCount = CodingUserInfoKey(rawValue: "processorCount")

    init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        id = try values.decode(String.self, forKey: .id)
        variables = try values.decode([String].self, forKey: .variables)
        isAdvanced = try values.decodeIfPresent(Bool.self, forKey: .advanced) ?? false
        label = try values.decode(LocalizedText.self, forKey: .label)
        help = try values.decode(LocalizedText.self, forKey: .help)
        warning = try values.decodeIfPresent(LocalizedText.self, forKey: .warning)
        offPreference = try values.decodeIfPresent(String.self, forKey: .offPreference)
        let type = try values.decode(String.self, forKey: .type)
        if type == "key" {
            kind = .key
            defaultValue = .number(try values.decode(Int.self, forKey: .defaultValue))
            return
        }
        guard type == "integer" else {
            kind = .toggle
            defaultValue = try values.decode(Bool.self, forKey: .defaultValue) ? .on : .off
            return
        }
        let processors = Self.processorCount.flatMap { decoder.userInfo[$0] as? Int } ?? ProcessInfo.processInfo.processorCount
        let most = (try? values.decode(Int.self, forKey: .max)) ?? processors   // else "cpus"
        let least = Swift.min(try values.decode(Int.self, forKey: .min), most)
        kind = .integer(range: least...most,
                        unlimited: try values.decodeIfPresent(Bool.self, forKey: .unlimited) ?? false,
                        warnBelow: try values.decodeIfPresent(Int.self, forKey: .warnBelow))
        if let number = try? values.decode(Int.self, forKey: .defaultValue) {
            defaultValue = .number(Swift.min(number, most))
        } else {
            defaultValue = try values.decode(String.self, forKey: .defaultValue) == "cpus" ? .number(most) : .game
        }
    }

    /// The value a text of options.txt stands for, brought within bounds; nil when it is not a value of this option.
    func value(from text: String) -> OptionValue? {
        switch kind {
        case .toggle:
            return text == "on" ? .on : text == "off" ? .off : nil
        case .integer(let range, let unlimited, _):
            if text == "game" { return defaultValue == .game ? .game : nil }
            guard !text.isEmpty, text.allSatisfy({ $0.isASCII && $0.isNumber }), let number = Int(text) else { return nil }
            return .number(number == 0 && unlimited ? 0 : min(max(number, range.lowerBound), range.upperBound))
        case .key:
            guard !text.isEmpty, text.allSatisfy({ $0.isASCII && $0.isNumber }), let code = Int(text) else { return nil }
            return .number(min(code, GameKey.codes.upperBound))
        }
    }

    /// The warning that goes with a value, if there is one.
    func warning(for value: OptionValue) -> LocalizedText? {
        guard case .integer(_, _, let warnBelow?) = kind, case .number(let number) = value, number < warnBelow else { return nil }
        return warning
    }
}
