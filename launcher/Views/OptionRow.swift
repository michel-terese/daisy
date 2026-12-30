import SwiftUI

/// One option: its control, its explanation, and what there is to know about the value chosen.
struct OptionRow: View {
    let option: GameOption
    let model: LauncherModel

    private var language: Language { model.language }

    var body: some View {
        VStack(alignment: .leading) {
            switch option.kind {
            case .toggle:
                Toggle(option.label.text(in: language), isOn: isOn)
                    .toggleStyle(.checkbox)
            case .integer(let range, let unlimited, _):
                if option.defaultValue == .game {
                    LimitControl(option: option, range: range, unlimited: unlimited, model: model)
                } else {
                    NumberSlider(label: option.label.text(in: language), number: number(default: range.upperBound), range: range)
                }
            case .key:
                KeyControl(label: option.label.text(in: language), texts: model.texts, code: number(default: 0))
            }
            Text(option.help.text(in: language))
                .font(.callout)
                .foregroundStyle(.secondary)
            if let variable = model.deciding(option) {
                Label(model.texts.decided(by: variable), systemImage: "terminal")
                    .font(.callout)
            } else if let warning = option.warning(for: model.value(of: option)) {
                Label(warning.text(in: language), systemImage: "exclamationmark.triangle.fill")
                    .font(.callout)
                    .foregroundStyle(.orange)
            }
        }
        .disabled(model.deciding(option) != nil)
    }

    private var isOn: Binding<Bool> {
        Binding { model.value(of: option) == .on } set: { model.set($0 ? .on : .off, for: option) }
    }

    private func number(default fallback: Int) -> Binding<Int> {
        Binding {
            if case .number(let number) = model.value(of: option) { number } else { fallback }
        } set: {
            model.set(.number($0), for: option)
        }
    }
}
