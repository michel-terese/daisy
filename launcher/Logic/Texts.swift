import Foundation

/// The launcher's own texts; those of the options come with the game's description.
struct Texts {
    let language: Language

    private func pick(_ english: String, _ french: String) -> String {
        language == .french ? french : english
    }

    var play: String { pick("Play", "Jouer") }
    var defaults: String { pick("Defaults", "Par défaut") }
    var advanced: String { pick("Advanced", "Avancé") }
    var saves: String { pick("Saves", "Sauvegardes") }
    var openSaves: String { pick("Open Saves", "Ouvrir les sauvegardes") }
    var copySaves: String { pick("Copy Saves…", "Copier les sauvegardes…") }
    var openLog: String { pick("Open Last Log", "Ouvrir le dernier journal") }
    var hide: String { pick("Don’t show this window again", "Ne plus afficher cette fenêtre") }
    var hideHelp: String { pick("Hold ⌥ while the game opens to show it again.", "Pour la revoir, gardez ⌥ enfoncée à l’ouverture du jeu.") }
    var gameSetting: String { pick("Game’s setting", "Réglage du jeu") }
    var limited: String { pick("Limited to", "Limité à") }
    var unlimited: String { pick("No limit", "Sans limite") }
    var problem: String { pick("Something went wrong", "Un problème est survenu") }
    var noDescription: String { pick("The description of this game’s options cannot be read. Convert the game again.",
                                     "La description des options de ce jeu est illisible. Convertissez de nouveau le jeu.") }

    func decided(by variable: String) -> String {
        pick("Set by \(variable) where the game was started from.", "Fixé par \(variable), là d’où le jeu a été lancé.")
    }
    func notWritten(_ reason: String) -> String { pick("The choices could not be saved: \(reason)", "Les choix n’ont pas pu être enregistrés : \(reason)") }
    func notStarted(_ reason: String) -> String { pick("The game could not be started: \(reason)", "Le jeu n’a pas pu être lancé : \(reason)") }
    func notOpened(_ reason: String) -> String { pick("It could not be opened: \(reason)", "L’ouverture a échoué : \(reason)") }
    func notCopied(_ reason: String) -> String { pick("The saves could not be copied: \(reason)", "Les sauvegardes n’ont pas pu être copiées : \(reason)") }
}
