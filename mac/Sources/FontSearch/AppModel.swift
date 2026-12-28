import AppKit
import Observation
import SwiftUI
import UniformTypeIdentifiers

enum Source: Hashable {
    case all, favorites, recent
    case kind(String)

    var title: String {
        switch self {
        case .all: "All fonts"
        case .favorites: "Favorites"
        case .recent: "Recently added"
        case .kind(let k): k.prefix(1).uppercased() + k.dropFirst()
        }
    }
}

enum SearchMode: String, CaseIterable, Identifiable {
    case auto, literal, vibe
    var id: String { rawValue }
    var label: String {
        switch self {
        case .auto: "Auto"
        case .literal: "Literal"
        case .vibe: "Vibe"
        }
    }
    var help: String {
        switch self {
        case .auto: "Plain searches stay on your Mac; descriptions of a whole world use Vibe Search when you press Return"
        case .literal: "Match your words against the tags only. Nothing is sent anywhere"
        case .vibe: "Always read the search as a creative brief, with Claude, when you press Return"
        }
    }
}

struct ImageQuery {
    let image: NSImage
    var reading = ""
    var facets: [String: [String]] = [:]
    var resembles: [String] = []
    var loading = true
}

@MainActor
@Observable
final class AppModel {
    enum Phase: Equatable { case connecting, ready, failed(String) }

    let engine = Engine()
    var phase: Phase = .connecting
    var library: Library?

    var query = "" {
        didSet {
            guard query != oldValue else { return }
            if !query.isEmpty { image = nil }
            if vibe != nil, query != vibe?.query { leaveVibe(keepMode: true) }
            scheduleSearch()
        }
    }
    var source: Source = .all { didSet { if source != oldValue { scheduleSearch(immediate: true) } } }
    var filters = SearchFilters() { didSet { if filters != oldValue { scheduleSearch(immediate: true) } } }

    var results: [FontResult] = []
    var searching = false
    var selection: Int? { didSet { if selection != oldValue { loadDetail() } } }
    var detail: FamilyDetail?

    var previewText = ""
    var previewSize: Double = 34
    var showInspector = true
    var image: ImageQuery?
    var notice: String?

    // Vibe Search
    var mode: SearchMode = SearchMode(rawValue: UserDefaults.standard.string(forKey: "searchMode") ?? "") ?? .auto {
        didSet { UserDefaults.standard.set(mode.rawValue, forKey: "searchMode") }
    }
    var vibe: VibeResponse?                 // the current Vibe session, nil for plain searches
    var vibeDirection: String?              // nil = All matches
    var vibeBusy: String?                   // what Claude is doing right now, for the panel
    var vibeProblem: VibeErrorInfo?         // why Vibe Search didn't run (plain results are shown instead)
    var vibeSettings: VibeSettings?
    var showConsent = false
    var pendingVibe: String?
    var intentHint: VibeIntent?
    var understood: Understood?
    var vibeRequest = 0                     // newest request id; older answers are ignored
    var showTags = false
    var teachWord: String?                  // opens the keyword editor for this word

    var folders: [FontFolder] = []
    var showSetup = false
    var hasKey: Bool { library?.imageSearch ?? false }

    private var searchTask: Task<Void, Never>?
    private var detailTask: Task<Void, Never>?
    private var pollTask: Task<Void, Never>?
    private var lastGeneration = -1

    var sample: String { previewText.isEmpty ? (library?.previewText ?? "Hamburgefonstiv") : previewText }

    // MARK: Lifecycle

    func start() async {
        phase = .connecting
        do {
            try await engine.connect()
            phase = .ready
            await reloadLibrary()
            // A key saved by the app but unknown to an engine that was already running: hand it over.
            if !hasKey, let key = Keychain.readKey() {
                try? await engine.setKey(key)
                await reloadLibrary()
            }
            await loadFolders()
            vibeSettings = library?.vibe
            Updater.shared.enginePID = engine.childPID
            Updater.shared.start()
            // For checking the app without clicking: open -a "Font Search" --args -initialQuery "spooky"
            if let q = UserDefaults.standard.string(forKey: "initialQuery") { query = q }
            if let p = UserDefaults.standard.string(forKey: "initialImage") { takeImage(url: URL(fileURLWithPath: p)) }
            if UserDefaults.standard.bool(forKey: "initialVibe"), !query.isEmpty { runVibe(query) }
            if UserDefaults.standard.bool(forKey: "initialTags") { showTags = true }
            if !UserDefaults.standard.bool(forKey: "setupDone") || (library?.total ?? 0) == 0 { showSetup = true }
            scheduleSearch(immediate: true)
            startPolling()
        } catch {
            phase = .failed(error.localizedDescription)
        }
    }

    func reloadLibrary() async {
        guard let lib = try? await engine.library() else { return }
        library = lib
        if lastGeneration >= 0, lib.refresh.generation != lastGeneration { scheduleSearch(immediate: true) }
        lastGeneration = lib.refresh.generation
    }

    /// While the engine is picking up new fonts, keep the sidebar status and results fresh.
    private func startPolling() {
        pollTask?.cancel()
        pollTask = Task { [weak self] in
            while !Task.isCancelled {
                guard let self else { return }
                let busy = self.library?.refresh.busy ?? false
                try? await Task.sleep(nanoseconds: busy ? 1_500_000_000 : 15_000_000_000)
                await self.reloadLibrary()
            }
        }
    }

    func rescan() {
        Task {
            try? await engine.refresh()
            try? await Task.sleep(nanoseconds: 400_000_000)
            await reloadLibrary()
        }
    }

    // MARK: Setup and settings

    /// Check the key with the engine first; only a working key is stored.
    func saveKey(_ key: String) async throws {
        let k = key.trimmingCharacters(in: .whitespacesAndNewlines)
        try await engine.setKey(k)
        Keychain.saveKey(k)
        await reloadLibrary()
    }

    func loadFolders() async {
        if let f = try? await engine.folders() { folders = f }
    }

    func addFolders() {
        let panel = NSOpenPanel()
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        panel.allowsMultipleSelection = true
        panel.prompt = "Add"
        panel.message = "Choose the folders you keep fonts in"
        guard panel.runModal() == .OK else { return }
        let paths = panel.urls.map(\.path)
        Task {
            do { folders = try await engine.editFolders(add: paths) } catch { notice = error.localizedDescription }
            await reloadLibrary()
        }
    }

    func removeFolder(_ folder: FontFolder) {
        Task {
            do { folders = try await engine.editFolders(remove: [folder.path]) } catch { notice = error.localizedDescription }
            await reloadLibrary()
        }
    }

    func finishSetup() {
        UserDefaults.standard.set(true, forKey: "setupDone")
        showSetup = false
        scheduleSearch(immediate: true)
    }

    func openDataFolder() {
        NSWorkspace.shared.open(Engine.dataHome)
    }

    // MARK: Search

    func scheduleSearch(immediate: Bool = false) {
        guard phase == .ready, image == nil else { return }
        if vibe != nil { rerunVibeForFilters(); return }
        searchTask?.cancel()
        let text = query
        var f = filters
        switch source {
        case .all: break
        case .favorites: f.favorites = true
        case .recent: f.recent = true
        case .kind(let k): f.kind = k
        }
        searchTask = Task { [weak self] in
            if !immediate { try? await Task.sleep(nanoseconds: 180_000_000) }
            guard !Task.isCancelled, let self else { return }
            self.searching = true
            defer { self.searching = false }
            do {
                let resp = try await self.engine.search(text, filters: f)
                let res = resp.results
                guard !Task.isCancelled, self.vibe == nil else { return }
                self.understood = resp.understood
                self.results = res
                if !immediate { self.updateIntentHint(text) }
                if let sel = self.selection, !res.contains(where: { $0.id == sel }) {
                    self.selection = res.first?.id
                } else if self.selection == nil {
                    self.selection = res.first?.id
                }
            } catch {
                if !Task.isCancelled { self.notice = error.localizedDescription }
            }
        }
    }

    func searchImage(data: Data, mime: String, preview: NSImage) {
        guard library?.imageSearch == true else {
            notice = "Image search needs the Anthropic API key. Run the installer again to add it."
            return
        }
        searchTask?.cancel()
        image = ImageQuery(image: preview)
        query = ""  // set after `image`, so it doesn't start a text search
        let note = ""
        searchTask = Task { [weak self] in
            guard let self else { return }
            do {
                let r = try await self.engine.imageSearch(data, mime: mime, note: note)
                guard !Task.isCancelled, self.image != nil else { return }
                self.image = ImageQuery(image: preview, reading: r.reading, facets: r.facets,
                                        resembles: r.resembles, loading: false)
                self.results = r.results
                self.selection = r.results.first?.id
            } catch {
                self.image = nil
                self.notice = error.localizedDescription
                self.scheduleSearch(immediate: true)
            }
        }
    }

    func clearImage() {
        image = nil
        scheduleSearch(immediate: true)
    }

    /// Accept an image from a drop, a paste or an open panel.
    func takeImage(from providers: [NSItemProvider]) -> Bool {
        if let p = providers.first(where: { $0.hasItemConformingToTypeIdentifier(UTType.fileURL.identifier) }) {
            _ = p.loadObject(ofClass: URL.self) { url, _ in
                guard let url else { return }
                Task { @MainActor in self.takeImage(url: url) }
            }
            return true
        }
        if let p = providers.first(where: { $0.hasItemConformingToTypeIdentifier(UTType.image.identifier) }) {
            p.loadDataRepresentation(forTypeIdentifier: UTType.image.identifier) { data, _ in
                guard let data else { return }
                Task { @MainActor in self.takeImage(data: data) }
            }
            return true
        }
        return false
    }

    func takeImage(url: URL) {
        guard let data = try? Data(contentsOf: url) else { return }
        takeImage(data: data)
    }

    func takeImage(data: Data) {
        guard let img = NSImage(data: data) else {
            notice = "That file isn't an image Font Search can read."
            return
        }
        // Send a PNG or JPEG of sensible size; the model doesn't need more than ~1568 px.
        let payload = Self.encode(img)
        searchImage(data: payload.data, mime: payload.mime, preview: img)
    }

    private static func encode(_ img: NSImage) -> (data: Data, mime: String) {
        let maxSide: CGFloat = 1568
        var rect = CGRect(origin: .zero, size: img.size)
        let scale = min(1, maxSide / max(rect.width, rect.height, 1))
        rect.size = CGSize(width: rect.width * scale, height: rect.height * scale)
        guard let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
            return (img.tiffRepresentation ?? Data(), "image/png")
        }
        let rep = NSBitmapImageRep(cgImage: cg)
        rep.size = rect.size
        let w = Int(rect.width.rounded()), h = Int(rect.height.rounded())
        guard let scaled = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: max(w, 1), pixelsHigh: max(h, 1),
                                            bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                                            colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0) else {
            return (rep.representation(using: .jpeg, properties: [.compressionFactor: 0.88]) ?? Data(), "image/jpeg")
        }
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: scaled)
        NSGraphicsContext.current?.imageInterpolation = .high
        rep.draw(in: CGRect(x: 0, y: 0, width: w, height: h))
        NSGraphicsContext.restoreGraphicsState()
        let jpeg = scaled.representation(using: .jpeg, properties: [.compressionFactor: 0.88]) ?? Data()
        return (jpeg, "image/jpeg")
    }

    // MARK: Detail and edits

    private func loadDetail() {
        detailTask?.cancel()
        guard let id = selection else { detail = nil; return }
        detailTask = Task { [weak self] in
            guard let self else { return }
            if let d = try? await self.engine.family(id), !Task.isCancelled { self.detail = d }
        }
    }

    func toggleFavorite(_ id: Int) {
        let on = !(results.first { $0.id == id }?.favorite ?? detail?.favorite ?? false)
        if let i = results.firstIndex(where: { $0.id == id }) { results[i].favorite = on }
        if detail?.id == id { detail?.favorite = on }
        Task {
            do { try await engine.setFavorite(id, on) } catch { notice = error.localizedDescription }
            await reloadLibrary()
            if source == .favorites { scheduleSearch(immediate: true) }
        }
    }

    func removeTag(_ facet: String, _ value: String) {
        guard let id = detail?.id else { return }
        Task {
            try? await engine.editTags(id, remove: [(facet, value)])
            loadDetail()
        }
    }

    func addTag(_ facet: String, _ value: String) {
        let v = value.trimmingCharacters(in: .whitespaces).lowercased()
        guard let id = detail?.id, !v.isEmpty else { return }
        Task {
            try? await engine.editTags(id, add: [(facet, v)])
            loadDetail()
        }
    }

    func reveal(_ path: String) {
        NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: path)])
    }

    func copyName(_ name: String) {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(name, forType: .string)
    }
}
