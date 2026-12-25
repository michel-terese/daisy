import Foundation

/// Contents/Resources/daisy-game.json: the game's title, where it keeps its saves (below its data folder), and its options.
struct GameDescription: Decodable, Equatable {
    let title: String
    let saves: String
    let options: [GameOption]

    static func load(from url: URL, processorCount: Int = ProcessInfo.processInfo.processorCount) throws -> GameDescription {
        let decoder = JSONDecoder()
        if let key = GameOption.processorCount { decoder.userInfo[key] = processorCount }
        return try decoder.decode(GameDescription.self, from: Data(contentsOf: url))
    }
}
