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
    var showSaves: String { pick("Show Saves", "Afficher les sauvegardes") }
    var importSaves: String { pick("Import Saves Folder…", "Importer un dossier de sauvegardes…") }
    var openLog: String { pick("Open Last Log", "Ouvrir le dernier journal") }
    var hide: String { pick("Don’t show this window again", "Ne plus afficher cette fenêtre") }
    var hideHelp: String { pick("Hold ⌥ while the game opens to show it again.", "Pour la revoir, gardez ⌥ enfoncée à l’ouverture du jeu.") }
    var gameSetting: String { pick("Game’s setting", "Réglage du jeu") }
    var limited: String { pick("Limited to", "Limité à") }
    var unlimited: String { pick("No limit", "Sans limite") }
    var importDone: String { pick("Saves imported", "Sauvegardes importées") }
    var alreadyTheSaves: String { pick("These are already the saves the game uses.", "Ce sont déjà les sauvegardes utilisées par le jeu.") }
    var problem: String { pick("Something went wrong", "Un problème est survenu") }
    var noDescription: String { pick("The description of this game’s options cannot be read. Convert the game again.",
                                     "La description des options de ce jeu est illisible. Convertissez de nouveau le jeu.") }

    func decided(by variable: String) -> String {
        pick("Set by \(variable) where the game was started from.", "Fixé par \(variable), là d’où le jeu a été lancé.")
    }
    func notWritten(_ reason: String) -> String { pick("The choices could not be saved: \(reason)", "Les choix n’ont pas pu être enregistrés : \(reason)") }
    func notStarted(_ reason: String) -> String { pick("The game could not be started: \(reason)", "Le jeu n’a pas pu être lancé : \(reason)") }
    func notOpened(_ reason: String) -> String { pick("It could not be opened: \(reason)", "L’ouverture a échoué : \(reason)") }
    func notImported(_ reason: String) -> String { pick("The saves could not be imported: \(reason)", "Les sauvegardes n’ont pas pu être importées : \(reason)") }
    func noSaves(in chosen: String) -> String {
        pick("“\(chosen)” holds no saves of this game. Choose a copy of the folder that Show Saves opens, or of a folder in it. Nothing was changed.",
             "« \(chosen) » ne contient pas de sauvegardes de ce jeu. Choisissez une copie du dossier qu’ouvre « Afficher les sauvegardes », ou d’un dossier qu’il contient. Rien n’a été modifié.")
    }
    func imported(former: String?) -> String {
        guard let former else { return pick("The game will use them.", "Le jeu les utilisera.") }
        return pick("The game will use them. The former ones were kept in: \(former)", "Le jeu les utilisera. Les anciennes sont conservées dans : \(former)")
    }
}
