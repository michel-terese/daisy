import SwiftUI

/// The button that keeps the whole game in one file, and how far it is.
struct InstallerSection: View {
    let model: LauncherModel
    let maker: PackageMaker
    @State private var choosesFolder = false

    private var texts: Texts { model.texts }

    var body: some View {
        Section(texts.backup) {
            if maker.isRunning {
                ProgressView(value: maker.progress) {
                    Text(texts.makingInstaller)
                } currentValueLabel: {
                    HStack {
                        Text(maker.progress, format: .percent.precision(.fractionLength(0)))
                        if let remaining = maker.remaining { Text(texts.remaining(remaining)) }
                    }
                }
                Button(texts.cancel, systemImage: "xmark", action: maker.cancel)
            } else {
                VStack(alignment: .leading) {
                    Button(texts.makeInstaller, systemImage: "shippingbox") { choosesFolder = true }
                    Text(texts.makeInstallerHelp)
                        .font(.callout)
                        .foregroundStyle(.secondary)
                }
            }
        }
        .fileImporter(isPresented: $choosesFolder, allowedContentTypes: [.folder]) { choice in
            Task { await model.makeInstaller(in: choice) }
        }
        .fileDialogMessage(texts.chooseInstallerFolder)
        .fileDialogConfirmationLabel(texts.saveHere)
    }
}
