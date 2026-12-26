import Foundation

/// Contents/Resources/daisy-game.json: the options of a program and, for a game DAISY knows, its title and where it keeps
/// its saves (below its data folder).
struct GameDescription: Decodable, Equatable {
    let title: String?
    let saves: String?
    let options: [GameOption]

    static func load(from url: URL, processorCount: Int = ProcessInfo.processInfo.processorCount) throws -> GameDescription {
        let decoder = JSONDecoder()
        if let key = GameOption.processorCount { decoder.userInfo[key] = processorCount }
        return try decoder.decode(GameDescription.self, from: Data(contentsOf: url))
    }
}
