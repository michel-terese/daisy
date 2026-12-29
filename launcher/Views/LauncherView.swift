import SwiftUI
import UniformTypeIdentifiers

struct LauncherView: View {
    @Bindable var model: LauncherModel
    @State private var showsAdvanced = false
    @State private var choosesFolder = false

    private var texts: Texts { model.texts }

    var body: some View {
        VStack(spacing: 0) {
            LauncherHeader(title: model.title)
            Form {
                Section {
                    ForEach(model.mainOptions) { OptionRow(option: $0, model: model) }
                }
                Section(texts.advanced, isExpanded: $showsAdvanced) {
                    ForEach(model.advancedOptions) { OptionRow(option: $0, model: model) }
                    Button(texts.openLog, systemImage: "doc.text", action: openLog)
                        .disabled(!model.hasLog)
                }
                if model.saves != nil {
                    Section(texts.saves) {
                        HStack {
                            Button(texts.showSaves, systemImage: "folder", action: showSaves)
                                .disabled(!model.hasSaves)
                            Button(texts.importSaves, systemImage: "square.and.arrow.down", action: chooseFolder)
                        }
                    }
                }
                if let maker = model.maker { InstallerSection(model: model, maker: maker) }
            }
            .formStyle(.grouped)
            Divider()
            // about the window itself: apart from the sections, which are about the game
            Toggle(isOn: $model.hidesLauncher) {
                Text(texts.hide)
                Text(texts.hideHelp)
                    .font(.callout)
                    .foregroundStyle(.secondary)
            }
            .toggleStyle(.checkbox)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding([.horizontal, .top])
            HStack {
                Button(texts.defaults, action: model.restoreDefaults)
                    .disabled(model.hasDefaults)
                Spacer()
                Button(texts.play, systemImage: "play.fill", action: model.play)
                    .buttonStyle(.borderedProminent)
                    .keyboardShortcut(.defaultAction)
                    .disabled(model.maker?.isRunning == true)
            }
            .controlSize(.large)
            .padding()
        }
        .frame(width: 560, height: (model.saves == nil ? 520 : 680) + (model.mainOptions.count > 2 ? 80 : 0) + (model.maker == nil ? 0 : 110))
        .fileImporter(isPresented: $choosesFolder, allowedContentTypes: [.folder], onCompletion: model.importSaves)
        .alert(texts.problem, isPresented: Binding { model.problem != nil } set: { if !$0 { model.problem = nil } }) {
        } message: {
            Text(model.problem ?? "")
        }
        .alert(model.noticeTitle, isPresented: Binding { model.notice != nil } set: { if !$0 { model.notice = nil } }) {
        } message: {
            Text(model.notice ?? "")
        }
    }

    private func openLog() {
        if let log = model.folder.lastLog { open(log) }
    }
    private func showSaves() {
        if let saves = model.saves { open(saves) }
    }
    private func chooseFolder() { choosesFolder = true }

    /// SwiftUI's `openURL` does nothing here, and does not say so: the system is asked directly.
    private func open(_ url: URL) {
        Task {
            do {
                _ = try await NSWorkspace.shared.open(url, configuration: NSWorkspace.OpenConfiguration())
            } catch {
                model.problem = texts.notOpened(error.localizedDescription)
            }
        }
    }
}
