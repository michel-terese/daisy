import Foundation

/// A text of a game's description, in both languages.
struct LocalizedText: Decodable, Equatable {
    let en: String
    let fr: String

    func text(in language: Language) -> String {
        language == .french ? fr : en
    }
}
