import SwiftUI

/// A limit the game can keep for itself, that can be a number or, for some options, none at all.
struct LimitControl: View {
    private enum Choice { case game, limited, unlimited }

    /// Where the slider starts: the rate most screens have.
    private static let usual = 60

    let option: GameOption
    let range: ClosedRange<Int>
    let unlimited: Bool
    let model: LauncherModel

    var body: some View {
        Picker(option.label.text(in: model.language), selection: choice) {
            Text(model.texts.gameSetting).tag(Choice.game)
            Text(model.texts.limited).tag(Choice.limited)
            if unlimited { Text(model.texts.unlimited).tag(Choice.unlimited) }
        }
        if case .number(let number) = model.value(of: option), number > 0 {
            NumberSlider(label: model.texts.limited, number: Binding { number } set: { model.set(.number($0), for: option) }, range: range, step: 5)
        }
    }

    private var choice: Binding<Choice> {
        Binding {
            switch model.value(of: option) {
            case .number(0): .unlimited
            case .number: .limited
            default: .game
            }
        } set: { choice in
            switch choice {
            case .game: model.set(.game, for: option)
            case .limited: model.set(.number(Self.usual), for: option)
            case .unlimited: model.set(.number(0), for: option)
            }
        }
    }
}
