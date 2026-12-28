import AppKit
import SwiftUI
import UniformTypeIdentifiers

@main
struct FontSearchApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var delegate
    @State private var model = AppModel()
    @AppStorage("appearance") private var appearance: Appearance = .system

    var body: some Scene {
        Window("Font Search", id: "main") {
            ContentView()
                .environment(model)
                .preferredColorScheme(appearance.scheme)
                .task {
                    delegate.model = model
                    await model.start()
                }
        }
        .defaultSize(width: 1280, height: 820)
        .windowResizability(.contentMinSize)
        .windowToolbarStyle(.unified(showsTitle: false))
        .commands {
            CommandGroup(after: .appInfo) {
                Button("Check for Updates…") { Task { await Updater.shared.check(manual: true) } }
            }
            CommandGroup(after: .newItem) {
                Button("Search by Image…") { openImagePanel(model) }
                    .keyboardShortcut("o", modifiers: [.command])
            }
            CommandGroup(replacing: .newItem) {}
            CommandGroup(after: .toolbar) {
                Picker("Appearance", selection: $appearance) {
                    ForEach(Appearance.allCases) { Text($0.label).tag($0) }
                }
                Divider()
                Button("Look for New Fonts") { model.rescan() }
                    .keyboardShortcut("r", modifiers: [.command])
                Button("Browse Tags…") { model.showTags = true }
                    .keyboardShortcut("t", modifiers: [.command, .shift])
            }
            CommandMenu("Search") {
                Picker("Mode", selection: Binding(get: { model.mode }, set: { model.mode = $0 })) {
                    ForEach(SearchMode.allCases) { Text($0.label).tag($0) }
                }
                Button("Interpret with Vibe Search") { model.runVibe(model.query) }
                    .keyboardShortcut(.return, modifiers: [.command])
                    .disabled(model.query.isEmpty)
                Button("Search Literally") { model.leaveVibe() }
                    .disabled(model.vibe == nil)
            }
        }

        Settings {
            SettingsView()
                .environment(model)
                .preferredColorScheme(appearance.scheme)
        }
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    var model: AppModel?

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    func applicationWillTerminate(_ notification: Notification) {
        MainActor.assumeIsolated { model?.engine.shutdown() }
    }
}

@MainActor
func openImagePanel(_ model: AppModel) {
    let panel = NSOpenPanel()
    panel.allowedContentTypes = [.image]
    panel.allowsMultipleSelection = false
    panel.message = "Choose a picture with lettering you like"
    if panel.runModal() == .OK, let url = panel.url { model.takeImage(url: url) }
}
