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
            Section {
                Toggle("Vibe Search", isOn: binding("vibe_enabled", \.vibeEnabled))
                Toggle("Send descriptions to Claude", isOn: binding("vibe_consent", \.vibeConsent))
                    .disabled(!(model.vibeSettings?.vibeEnabled ?? true))
                Toggle("Reuse interpretations of the same search", isOn: binding("vibe_cache", \.vibeCache))
                Toggle("Keep a history of Vibe searches", isOn: binding("vibe_history", \.vibeHistory))
                HStack {
                    Button("Clear Saved Interpretations") { model.clearVibeCache() }
                        .disabled((model.vibeSettings?.cached ?? 0) == 0)
                    if let n = model.vibeSettings?.cached { Text("\(n) saved").foregroundStyle(Theme.muted) }
                }
            } header: {
                Text("Vibe Search")
            } footer: {
                Text("Vibe Search uses Claude to interpret descriptions such as “a luxury hotel run by vampires”. Only your search text is sent to Anthropic; your font library and font files stay on your Mac. Ordinary searches never leave your Mac.")
                    .font(.caption).foregroundStyle(Theme.muted)
            }
            Section("Font folders") {
                FolderList()
                Button("Look for New Fonts") { model.rescan() }
            }
            UpdateSettings()
            Section("Look") {
                Picker("Appearance", selection: $appearance) {
                    ForEach(Appearance.allCases) { Text($0.label).tag($0) }
                }
                .pickerStyle(.segmented)
            }
            Section {
                Button("Browse Tags and Keywords…") { model.showTags = true }
                Button("Show Font Search's Data Folder") { model.openDataFolder() }
                Button("Run Setup Again") { model.showSetup = true }
            }
        }
        .formStyle(.grouped)
        .frame(width: 540, height: 680)
        .task {
            await model.loadFolders()
            if let s = try? await model.engine.vibeSettings() { model.vibeSettings = s }
        }
    }

    private func binding(_ key: String, _ path: KeyPath<VibeSettings, Bool>) -> Binding<Bool> {
        Binding(get: { model.vibeSettings?[keyPath: path] ?? (key == "vibe_enabled" || key == "vibe_cache") },
                set: { model.setVibeSetting(key, $0) })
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
