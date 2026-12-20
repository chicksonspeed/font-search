import SwiftUI

/// First run: welcome, API key, font folders, then the fonts are described in the background.
struct SetupView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var step = 0
    @State private var key = ""
    @State private var checking = false
    @State private var keyError: String?

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 4) {
                ForEach(0..<4) { i in
                    Capsule().fill(i <= step ? Theme.ink : Theme.line).frame(height: 3)
                }
                Text("\(step + 1) of 4").font(Theme.mono).foregroundStyle(Theme.muted).padding(.leading, 10)
            }
            .padding(.horizontal, 24)
            .padding(.top, 20)
            .accessibilityElement(children: .ignore)
            .accessibilityLabel("Step \(step + 1) of 4")

            Group {
                switch step {
                case 0: welcome
                case 1: keyStep
                case 2: foldersStep
                default: describeStep
                }
            }
            .id(step)
            .transition(reduceMotion ? .opacity : .opacity.combined(with: .offset(y: 6)))
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            .padding(.horizontal, 40)
            .padding(.top, 28)

            HStack {
                if step > 0 && step < 3 {
                    Button("Back") { go(step - 1) }.buttonStyle(.borderless).foregroundStyle(Theme.muted)
                }
                Spacer()
                footerButtons
            }
            .padding(20)
        }
        .frame(width: 560, height: 480)
        .background(Theme.bg)
        .animation(reduceMotion ? nil : .easeOut(duration: 0.28), value: step)
        .interactiveDismissDisabled()
    }

    // MARK: Steps

    private var welcome: some View {
        VStack(alignment: .leading, spacing: 16) {
            Image(nsImage: NSApp.applicationIconImage)
                .resizable().frame(width: 84, height: 84)
                .padding(.leading, -8)
                .accessibilityHidden(true)
            Text("Find fonts by how they feel").font(.system(size: 26, weight: .semibold))
            Text("Font Search looks at each of your fonts once and describes it. Then you search in plain words, or with a picture.")
                .font(.system(size: 15)).foregroundStyle(Theme.muted).fixedSize(horizontal: false, vertical: true)
            Text("Fonts are only read, never changed. Searching works offline.")
                .font(.system(size: 13)).foregroundStyle(Theme.muted)
        }
    }

    private var keyStep: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Connect to Claude").font(.system(size: 26, weight: .semibold))
            Text("Font Search uses Claude to describe your fonts and read pictures. Paste an Anthropic API key. It is kept in your Keychain.")
                .font(.system(size: 15)).foregroundStyle(Theme.muted).fixedSize(horizontal: false, vertical: true)
            if model.hasKey && key.isEmpty {
                Label("A working key is saved.", systemImage: "checkmark").foregroundStyle(Theme.text)
            }
            SecureField("API key", text: $key, prompt: Text(model.hasKey ? "Paste a new key to replace it" : "sk-ant-…"))
                .textFieldStyle(.roundedBorder)
                .controlSize(.large)
                .onSubmit { checkKey() }
            if let keyError {
                Text(keyError).foregroundStyle(.red).font(.system(size: 12)).fixedSize(horizontal: false, vertical: true)
            }
            Link("Get a key at console.anthropic.com", destination: URL(string: "https://console.anthropic.com/settings/keys")!)
                .foregroundStyle(Theme.muted)
        }
    }

    private var foldersStep: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Where are your fonts?").font(.system(size: 26, weight: .semibold))
            Text("Fonts installed on this Mac are always included. Add any other folders you keep fonts in.")
                .font(.system(size: 15)).foregroundStyle(Theme.muted).fixedSize(horizontal: false, vertical: true)
            FolderList()
        }
    }

    private var describeStep: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Describing your fonts").font(.system(size: 26, weight: .semibold))
            if let r = model.library?.refresh, r.busy {
                Text("You can start searching now. The rest finish in the background.")
                    .font(.system(size: 15)).foregroundStyle(Theme.muted)
                if r.total > 0 {
                    HStack {
                        Text("\(r.done) / \(r.total)").font(.system(size: 12, design: .monospaced))
                        Spacer()
                    }
                    ProgressView(value: Double(r.done), total: Double(r.total)).tint(Theme.ink)
                } else {
                    Text(r.message.isEmpty ? "Looking for fonts…" : r.message).foregroundStyle(Theme.muted)
                    ProgressView().controlSize(.small)
                }
            } else {
                Text(model.hasKey
                     ? "\(model.library?.total ?? 0) font families are ready to search."
                     : "Your fonts are found. Add an API key in Settings to have them described.")
                    .font(.system(size: 15)).foregroundStyle(Theme.muted)
            }
        }
    }

    // MARK: Footer

    @ViewBuilder
    private var footerButtons: some View {
        switch step {
        case 0:
            Button("Get started") { go(1) }.buttonStyle(InkButton(primary: true)).keyboardShortcut(.defaultAction)
        case 1:
            if !model.hasKey {
                Button("Later") { go(2) }.buttonStyle(.borderless).foregroundStyle(Theme.muted)
                    .help("You can add the key later in Settings")
            }
            Button {
                if key.isEmpty && model.hasKey { go(2) } else { checkKey() }
            } label: {
                if checking { ProgressView().controlSize(.small) } else { Text(key.isEmpty && model.hasKey ? "Continue" : "Check key") }
            }
            .buttonStyle(InkButton(primary: true))
            .keyboardShortcut(.defaultAction)
            .disabled(checking || (key.isEmpty && !model.hasKey))
        case 2:
            Button("Describe my fonts") {
                Task { try? await model.engine.refresh(); await model.reloadLibrary() }
                go(3)
            }
            .buttonStyle(InkButton(primary: true))
            .keyboardShortcut(.defaultAction)
        default:
            Button("Start searching") { model.finishSetup() }
                .buttonStyle(InkButton(primary: true))
                .keyboardShortcut(.defaultAction)
        }
    }

    private func go(_ s: Int) { step = s }

    private func checkKey() {
        guard !key.isEmpty else { return }
        checking = true
        keyError = nil
        Task {
            do {
                try await model.saveKey(key)
                key = ""
                go(2)
            } catch {
                keyError = error.localizedDescription
            }
            checking = false
        }
    }
}

/// The font folders, with add and remove. Used by setup and Settings.
struct FolderList: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ForEach(model.folders) { f in
                HStack(spacing: 10) {
                    Image(systemName: "folder").foregroundStyle(Theme.muted)
                    Text(f.displayName).lineLimit(1).truncationMode(.middle)
                    if !f.exists { Text("missing").font(Theme.mono).foregroundStyle(.red) }
                    Spacer()
                    if !f.system {
                        Button { model.removeFolder(f) } label: { Image(systemName: "minus.circle") }
                            .buttonStyle(.borderless)
                            .foregroundStyle(Theme.muted)
                            .help("Stop searching this folder")
                            .accessibilityLabel("Remove \(f.displayName)")
                    }
                }
                .padding(.vertical, 9)
                .overlay(alignment: .bottom) { Divider() }
            }
            Button("Add folder…") { model.addFolders() }
                .buttonStyle(.borderless)
                .padding(.top, 10)
        }
    }
}
