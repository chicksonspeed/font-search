import SwiftUI
import UniformTypeIdentifiers

struct ContentView: View {
    @Environment(AppModel.self) private var model
    @State private var columns: NavigationSplitViewVisibility = .all
    @State private var dropTargeted = false
    @AppStorage("appearance") private var appearance: Appearance = .system

    var body: some View {
        VStack(spacing: 0) {
            if Updater.shared.showBar { UpdateBar().transition(.move(edge: .top).combined(with: .opacity)) }
            main
        }
        .animation(.easeOut(duration: 0.25), value: Updater.shared.showBar)
    }

    private var main: some View {
        @Bindable var model = model
        return NavigationSplitView(columnVisibility: $columns) {
            SidebarView()
                .navigationSplitViewColumnWidth(min: 180, ideal: 210, max: 280)
        } detail: {
            ZStack {
                switch model.phase {
                case .connecting:
                    ProgressView("Starting Font Search…").controlSize(.small)
                case .failed(let message):
                    EngineProblem(message: message) { Task { await model.start() } }
                case .ready:
                    ResultsView()
                }
                if dropTargeted { DropOverlay() }
            }
            .frame(minWidth: 360, maxWidth: .infinity, maxHeight: .infinity)
            .background(Theme.bg)
            .onDrop(of: [.fileURL, .image], isTargeted: $dropTargeted) { model.takeImage(from: $0) }
            .onPasteCommand(of: [.fileURL, .image, .png, .tiff, .jpeg]) { _ = model.takeImage(from: $0) }
            .inspector(isPresented: $model.showInspector) {
                InspectorView()
                    .inspectorColumnWidth(min: 280, ideal: 330, max: 420)
            }
        }
        .searchable(text: $model.query, placement: .toolbar, prompt: "Describe it: spooky victorian, or a luxury hotel run by vampires")
        .onSubmit(of: .search) { model.submitSearch() }
        .toolbar {
            ToolbarItemGroup(placement: .primaryAction) {
                Button { openImagePanel(model) } label: { Label("Search by Image", systemImage: "photo") }
                    .help("Find fonts that match a picture (or drop one on the window)")
                FiltersMenu()
                PreviewControls()
                Menu {
                    Picker("Appearance", selection: $appearance) {
                        ForEach(Appearance.allCases) { Text($0.label).tag($0) }
                    }
                    .pickerStyle(.inline)
                } label: {
                    Label("Appearance", systemImage: "circle.lefthalf.filled")
                }
                .menuIndicator(.hidden)
                .help("Light, dark or follow the system")
                Button { model.showInspector.toggle() } label: { Label("Details", systemImage: "sidebar.right") }
                    .help("Show or hide font details")
            }
        }
        .sheet(isPresented: $model.showSetup) {
            SetupView().environment(model)
        }
        .sheet(isPresented: $model.showTags) {
            TagsView().environment(model)
        }
        .vibeConsent(model)
        .alert("Font Search", isPresented: Binding(get: { model.notice != nil }, set: { if !$0 { model.notice = nil } })) {
            Button("OK", role: .cancel) {}
        } message: {
            Text(model.notice ?? "")
        }
    }
}

private struct FiltersMenu: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        @Bindable var model = model
        Menu {
            Toggle("Has italics", isOn: $model.filters.italic)
            Toggle("Variable fonts", isOn: $model.filters.variable)
            Toggle("Monospaced", isOn: $model.filters.mono)
            Toggle("Has å ä ö", isOn: $model.filters.swedish)
        } label: {
            Label(model.filters.activeCount > 0 ? "Filters (\(model.filters.activeCount))" : "Filters",
                  systemImage: model.filters.activeCount > 0
                      ? "line.3.horizontal.decrease.circle.fill" : "line.3.horizontal.decrease.circle")
        }
        .help("Filter by italics, variable fonts, monospacing or å ä ö")
    }
}

private struct PreviewControls: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        @Bindable var model = model
        HStack(spacing: 8) {
            TextField("Preview text", text: $model.previewText, prompt: Text(model.sample))
                .textFieldStyle(.roundedBorder)
                .frame(width: 150)
            Slider(value: $model.previewSize, in: 18...96)
                .frame(width: 80)
                .help("Preview size")
        }
    }
}

private struct DropOverlay: View {
    var body: some View {
        RoundedRectangle(cornerRadius: 16, style: .continuous)
            .strokeBorder(Theme.ink.opacity(0.5), style: StrokeStyle(lineWidth: 2, dash: [8, 6]))
            .background(RoundedRectangle(cornerRadius: 16, style: .continuous).fill(Theme.bg.opacity(0.85)))
            .overlay(Text("Drop a picture to find matching fonts").font(.title3).foregroundStyle(Theme.text))
            .padding(16)
            .allowsHitTesting(false)
    }
}

private struct EngineProblem: View {
    let message: String
    let retry: () -> Void

    var body: some View {
        VStack(spacing: 14) {
            Image(systemName: "exclamationmark.triangle").font(.system(size: 28)).foregroundStyle(Theme.muted)
            Text("Font Search can't start").font(.title3.weight(.semibold))
            Text(message).multilineTextAlignment(.center).foregroundStyle(Theme.muted).frame(maxWidth: 420)
            Button("Try Again", action: retry).keyboardShortcut(.defaultAction)
        }
        .padding(32)
    }
}
