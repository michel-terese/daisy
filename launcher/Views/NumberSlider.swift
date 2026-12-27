import SwiftUI

/// A whole number chosen with a slider, and read beside it.
struct NumberSlider: View {
    let label: String
    @Binding var number: Int
    let range: ClosedRange<Int>
    var step = 1

    var body: some View {
        LabeledContent(label) {
            HStack {
                Slider(value: position, in: Double(range.lowerBound)...Double(max(range.upperBound, range.lowerBound + 1)), step: Double(step)) {
                    Text(label)
                }
                .labelsHidden()
                Text(number, format: .number)
                    .monospacedDigit()
            }
        }
        .disabled(range.count < 2)
    }

    private var position: Binding<Double> {
        Binding { Double(number) } set: { number = Int($0.rounded()) }
    }
}
