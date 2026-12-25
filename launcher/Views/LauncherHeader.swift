import SwiftUI

struct LauncherHeader: View {
    let title: String

    var body: some View {
        HStack {
            Image(nsImage: NSApplication.shared.applicationIconImage)
                .accessibilityHidden(true)
            Text(title)
                .font(.title2)
                .bold()
            Spacer()
        }
        .padding([.horizontal, .top])
    }
}
