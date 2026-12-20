import SwiftUI

struct SettingsView: View {
    @Environment(AppModel.self) private var model
    @AppStorage("appearance") private var appearance: Appearance = .system
    @State private var key = ""
    @State private var checking = false
    @State private var message: String?

    var body: some View {
        Form {
            Section("Claude") {
                LabeledContent("API key") {
                    HStack {
                        SecureField("", text: $key, prompt: Text(model.hasKey ? "Saved. Paste a new key to replace it" : "sk-ant-…"))
                            .onSubmit(save)
                        Button(checking ? "Checking…" : "Save", action: save).disabled(key.isEmpty || checking)
                    }
                }
                if let message { Text(message).font(.caption).foregroundStyle(Theme.muted) }
                Link("Get a key at console.anthropic.com", destination: URL(string: "https://console.anthropic.com/settings/keys")!)
                    .font(.caption)
            }
            Section("Font folders") {
                FolderList()
                Button("Look for New Fonts") { model.rescan() }
            }
            Section("Look") {
                Picker("Appearance", selection: $appearance) {
                    ForEach(Appearance.allCases) { Text($0.label).tag($0) }
                }
                .pickerStyle(.segmented)
            }
            Section {
                Button("Show Font Search's Data Folder") { model.openDataFolder() }
                Button("Run Setup Again") { model.showSetup = true }
            }
        }
        .formStyle(.grouped)
        .frame(width: 520, height: 560)
        .task { await model.loadFolders() }
    }

    private func save() {
        guard !key.isEmpty else { return }
        checking = true
        message = nil
        Task {
            do {
                try await model.saveKey(key)
                key = ""
                message = "The key works and is saved in your Keychain."
            } catch {
                message = error.localizedDescription
            }
            checking = false
        }
    }
}
