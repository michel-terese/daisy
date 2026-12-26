import Foundation

/// Contents/Resources/daisy-game.json: the options of a program and, for a game DAISY knows, its title and where it keeps
/// its saves (below its data folder). `saveFiles` tells where the files are in there: `folder/folder/*.extension`.
struct GameDescription: Decodable, Equatable {
    let title: String?
    let saves: String?
    let saveFiles: String?
    let options: [GameOption]

    enum CodingKeys: String, CodingKey {
        case title, saves, options
        case saveFiles = "save_files"
    }

    static func load(from url: URL, processorCount: Int = ProcessInfo.processInfo.processorCount) throws -> GameDescription {
        let decoder = JSONDecoder()
        if let key = GameOption.processorCount { decoder.userInfo[key] = processorCount }
        return try decoder.decode(GameDescription.self, from: Data(contentsOf: url))
    }
}
