import Foundation

/// The two languages of the launcher. The app of a converted game has no translations of its own (they would change what
/// the game is told of the Mac's language), so the texts are chosen here.
enum Language: String {
    case english = "en", french = "fr"

    static func preferred(_ languages: [String] = Locale.preferredLanguages) -> Language {
        languages.first?.hasPrefix("fr") == true ? .french : .english
    }
}
