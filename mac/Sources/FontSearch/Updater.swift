import AppKit
import CryptoKit
import Foundation
import Observation

/// Checks GitHub for a newer release, downloads it, verifies it and swaps the app in place.
///
/// Safety: an update is installed only when its SHA-256 matches the checksum that GitHub
/// publishes for the file, it is signed and its signature verifies, it has the same bundle id,
/// and its version is higher than the running one. Anything else falls back to "open the
/// download page". The swap happens after the app quits, by a small helper script that keeps the
/// old copy until the new one is in place.
@MainActor
@Observable
final class Updater {
    struct Release: Equatable {
        let version: String
        let notes: String
        let page: URL
        let asset: URL
        let assetName: String
        let size: Int
        var sha256: String?          // from GitHub's asset digest, or a .sha256 file next to the DMG
        let checksumFile: URL?
    }

    enum State: Equatable {
        case idle
        case checking
        case upToDate
        case available(Release)
        case downloading(Release, Double)
        case installing(Release)
        case failed(String, Release?)
    }

    static let shared = Updater()
    static let defaultFeed = URL(string: "https://api.github.com/repos/chicksonspeed/font-search/releases/latest")!

    var state: State = .idle
    var lastChecked: Date? = UserDefaults.standard.object(forKey: "updateLastChecked") as? Date
    var autoCheck: Bool = UserDefaults.standard.object(forKey: "updateAutoCheck") as? Bool ?? true {
        didSet { UserDefaults.standard.set(autoCheck, forKey: "updateAutoCheck") }
    }
    /// Pid of the engine this app started, so the installer can wait for it to stop too.
    var enginePID: Int32?

    private var timer: Timer?
    private var downloadTask: Task<Void, Never>?

    static var currentVersion: String {
        Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "0"
    }

    private var feed: URL {
        // For testing against a local feed: --args -updateFeedURL http://127.0.0.1:8765/latest.json
        UserDefaults.standard.string(forKey: "updateFeedURL").flatMap(URL.init(string:)) ?? Self.defaultFeed
    }

    /// The bar shows for an available update unless the person said Later in the last 24 hours.
    var showBar: Bool {
        switch state {
        case .available(let r):
            let snoozed = UserDefaults.standard.string(forKey: "updateLaterVersion") == r.version
                && (UserDefaults.standard.object(forKey: "updateLaterUntil") as? Date ?? .distantPast) > Date()
            return !snoozed
        case .downloading, .installing: return true
        case .failed(_, let r): return r != nil
        default: return false
        }
    }

    // MARK: Checking

    func start() {
        guard Bundle.main.bundleURL.pathExtension == "app" else { return }   // `swift run` builds don't update
        Task {
            try? await Task.sleep(for: .seconds(4))
            if autoCheck { await check(manual: false) }
            if UserDefaults.standard.bool(forKey: "updateInstallNow"), case .available = state { install() }  // tests
        }
        timer = Timer.scheduledTimer(withTimeInterval: 6 * 3600, repeats: true) { _ in
            Task { @MainActor in
                let u = Updater.shared
                if u.autoCheck, !u.busy { await u.check(manual: false) }
            }
        }
    }

    var busy: Bool {
        switch state {
        case .checking, .downloading, .installing: true
        default: false
        }
    }

    func check(manual: Bool) async {
        guard !busy else { return }
        state = .checking
        do {
            var req = URLRequest(url: feed, timeoutInterval: 20)
            req.setValue("application/vnd.github+json", forHTTPHeaderField: "Accept")
            req.setValue("FontSearch/\(Self.currentVersion)", forHTTPHeaderField: "User-Agent")
            let (data, resp) = try await URLSession.shared.data(for: req)
            guard let http = resp as? HTTPURLResponse, http.statusCode == 200 else {
                throw UpdateError("GitHub answered \((resp as? HTTPURLResponse)?.statusCode ?? 0).")
            }
            lastChecked = Date()
            UserDefaults.standard.set(lastChecked, forKey: "updateLastChecked")
            guard let r = try Self.parse(data) else { state = .upToDate; return }
            if Self.isNewer(r.version, than: Self.currentVersion) {
                state = .available(r)
                if manual { UserDefaults.standard.removeObject(forKey: "updateLaterUntil") }
            } else {
                state = .upToDate
            }
        } catch {
            // A failed background check stays quiet; a manual one says why.
            state = manual ? .failed("Couldn't check for updates: \(error.localizedDescription)", nil) : .idle
        }
    }

    /// The GitHub "latest release" JSON -> a release with a DMG, or nil when there's nothing usable.
    nonisolated static func parse(_ data: Data) throws -> Release? {
        guard let json = try JSONSerialization.jsonObject(with: data) as? [String: Any],
              (json["draft"] as? Bool) != true, (json["prerelease"] as? Bool) != true,
              let tag = json["tag_name"] as? String,
              let assets = json["assets"] as? [[String: Any]] else { return nil }
        let version = tag.trimmingCharacters(in: CharacterSet(charactersIn: "vV"))
        guard let dmg = assets.first(where: {
            let n = ($0["name"] as? String ?? "").lowercased()
            return n.hasPrefix("font-search") && n.hasSuffix(".dmg")
        }), let name = dmg["name"] as? String,
              let urlString = dmg["browser_download_url"] as? String, let url = URL(string: urlString) else { return nil }
        let digest = (dmg["digest"] as? String).flatMap { d -> String? in
            d.lowercased().hasPrefix("sha256:") ? String(d.dropFirst(7)).lowercased() : nil
        }
        let sumFile = assets.first { ($0["name"] as? String) == name + ".sha256" }
            .flatMap { ($0["browser_download_url"] as? String).flatMap(URL.init(string:)) }
        let page = (json["html_url"] as? String).flatMap(URL.init(string:)) ?? url
        return Release(version: version, notes: json["body"] as? String ?? "", page: page, asset: url,
                       assetName: name, size: dmg["size"] as? Int ?? 0, sha256: digest, checksumFile: sumFile)
    }

    /// "1.10.0" > "1.9.2"; "v1.2" == "1.2.0". Anything after a "-" (like -beta) is ignored.
    nonisolated static func isNewer(_ a: String, than b: String) -> Bool {
        func parts(_ s: String) -> [Int] {
            s.trimmingCharacters(in: CharacterSet(charactersIn: "vV")).split(separator: "-").first
                .map { $0.split(separator: ".").map { Int($0) ?? 0 } } ?? []
        }
        let x = parts(a), y = parts(b)
        for i in 0..<max(x.count, y.count) {
            let l = i < x.count ? x[i] : 0, r = i < y.count ? y[i] : 0
            if l != r { return l > r }
        }
        return false
    }

    // MARK: The bar's buttons

    func later() {
        guard case .available(let r) = state else { return }
        UserDefaults.standard.set(r.version, forKey: "updateLaterVersion")
        UserDefaults.standard.set(Date().addingTimeInterval(24 * 3600), forKey: "updateLaterUntil")
        state = .available(r)   // keep it for Settings; the bar hides
    }

    func dismissFailure() {
        if case .failed(_, let r?) = state { state = .available(r); later() } else { state = .idle }
    }

    func cancel() {
        downloadTask?.cancel()
        if case .downloading(let r, _) = state { state = .available(r) }
    }

    func openPage() {
        let r: Release?
        switch state {
        case .available(let x), .downloading(let x, _), .installing(let x): r = x
        case .failed(_, let x): r = x
        default: r = nil
        }
        NSWorkspace.shared.open(r?.page ?? URL(string: "https://github.com/chicksonspeed/font-search/releases")!)
    }

    func install() {
        guard case .available(var r) = state else { return }
        state = .downloading(r, 0)
        downloadTask = Task {
            var workDir: URL?
            do {
                if r.sha256 == nil, let sumURL = r.checksumFile {
                    let (d, _) = try await URLSession.shared.data(from: sumURL)
                    r.sha256 = String(decoding: d, as: UTF8.self).split(whereSeparator: \.isWhitespace).first
                        .map { $0.lowercased() }
                }
                guard let expected = r.sha256, expected.count == 64 else {
                    throw UpdateError("This update has no checksum, so it can't be verified.")
                }
                let work = FileManager.default.temporaryDirectory
                    .appendingPathComponent("FontSearchUpdate-\(UUID().uuidString)", isDirectory: true)
                try FileManager.default.createDirectory(at: work, withIntermediateDirectories: true)
                workDir = work
                let progress = DownloadProgress { [weak self] f in
                    Task { @MainActor in
                        if case .downloading(let rr, _) = self?.state { self?.state = .downloading(rr, f) }
                    }
                }
                let (tmp, resp) = try await URLSession.shared.download(from: r.asset, delegate: progress)
                guard (resp as? HTTPURLResponse)?.statusCode == 200 else { throw UpdateError("The download failed.") }
                try Task.checkCancellation()
                let dmg = work.appendingPathComponent(r.assetName)
                try FileManager.default.moveItem(at: tmp, to: dmg)
                state = .installing(r)
                let newApp = try await Task.detached { try Self.prepare(dmg: dmg, in: work, expect: r) }.value
                try launchSwap(newApp: newApp, work: work)
                NSApp.terminate(nil)
            } catch is CancellationError {
                if let workDir { try? FileManager.default.removeItem(at: workDir) }
                state = .available(r)
            } catch {
                if let workDir { try? FileManager.default.removeItem(at: workDir) }   // don't leave 90 MB behind
                state = .failed(error.localizedDescription, r)
            }
        }
    }

    // MARK: Verifying and installing (off the main thread)

    /// Check the file, open the disk image, copy the app out, and check the app.
    nonisolated private static func prepare(dmg: URL, in work: URL, expect r: Release) throws -> URL {
        guard try sha256(of: dmg) == r.sha256 else {
            throw UpdateError("The downloaded file doesn't match its checksum, so it wasn't installed.")
        }
        let mount = work.appendingPathComponent("mount", isDirectory: true)
        try run("/usr/bin/hdiutil", ["attach", "-nobrowse", "-readonly", "-noautoopen", "-quiet",
                                     "-mountpoint", mount.path, dmg.path])
        defer { _ = try? run("/usr/bin/hdiutil", ["detach", "-quiet", "-force", mount.path]) }
        let source = mount.appendingPathComponent("Font Search.app")
        guard FileManager.default.fileExists(atPath: source.path) else {
            throw UpdateError("The disk image doesn't contain Font Search.")
        }
        let staged = work.appendingPathComponent("Font Search.app")
        try run("/usr/bin/ditto", [source.path, staged.path])
        let info = NSDictionary(contentsOf: staged.appendingPathComponent("Contents/Info.plist"))
        guard info?["CFBundleIdentifier"] as? String == Bundle.main.bundleIdentifier else {
            throw UpdateError("The download isn't Font Search.")
        }
        guard let v = info?["CFBundleShortVersionString"] as? String, isNewer(v, than: currentVersionOffMain()) else {
            throw UpdateError("The download isn't newer than this version.")
        }
        try run("/usr/bin/codesign", ["--verify", "--deep", "--strict", staged.path])
        return staged
    }

    nonisolated private static func currentVersionOffMain() -> String {
        Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "0"
    }

    nonisolated static func sha256(of url: URL) throws -> String {
        let h = try FileHandle(forReadingFrom: url)
        defer { try? h.close() }
        var hasher = SHA256()
        while let chunk = try h.read(upToCount: 1 << 20), !chunk.isEmpty { hasher.update(data: chunk) }
        return hasher.finalize().map { String(format: "%02x", $0) }.joined()
    }

    @discardableResult
    nonisolated private static func run(_ tool: String, _ args: [String]) throws -> String {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: tool)
        p.arguments = args
        let out = Pipe()
        p.standardOutput = out
        p.standardError = out
        try p.run()
        p.waitUntilExit()
        let text = String(decoding: out.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
        guard p.terminationStatus == 0 else {
            throw UpdateError("\(URL(fileURLWithPath: tool).lastPathComponent) failed: \(text.prefix(200))")
        }
        return text
    }

    /// A helper waits for this app (and its engine) to quit, swaps the bundle, and opens the new one.
    private func launchSwap(newApp: URL, work: URL) throws {
        let target = Bundle.main.bundleURL
        guard FileManager.default.isWritableFile(atPath: target.deletingLastPathComponent().path) else {
            throw UpdateError("Font Search can't replace itself in \(target.deletingLastPathComponent().path). "
                              + "Download the update and drag it to Applications.")
        }
        let script = work.appendingPathComponent("install.zsh")
        try """
        #!/bin/zsh
        # Font Search updater: wait for the old app to quit, swap it, start the new one.
        app_pid=$1; engine_pid=$2; new=$3; target=$4; log=$5
        exec >>"$log" 2>&1
        print "$(date) installing $new -> $target"
        for i in {1..600}; do
          if ! kill -0 $app_pid 2>/dev/null; then
            if [[ -z $engine_pid ]] || ! kill -0 $engine_pid 2>/dev/null; then break; fi
          fi
          sleep 0.2
        done
        [[ -n $engine_pid ]] && kill -0 $engine_pid 2>/dev/null && kill $engine_pid
        old="${new:h}/previous.app"
        if mv "$target" "$old" && mv "$new" "$target"; then
          xattr -dr com.apple.quarantine "$target" 2>/dev/null
          open "$target"
          rm -rf "${new:h}"   # the download, the old copy and this script
          print "$(date) done"
        else
          print "$(date) swap failed, restoring"
          [[ -d $target ]] || mv "$old" "$target"
          open "$target"
        fi
        """.write(to: script, atomically: true, encoding: .utf8)
        let log = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/FontSearch/update.log")
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/zsh")
        p.arguments = [script.path, String(ProcessInfo.processInfo.processIdentifier),
                       enginePID.map(String.init) ?? "", newApp.path, target.path, log.path]
        try p.run()   // keeps running after this app quits
    }
}

struct UpdateError: LocalizedError {
    let message: String
    init(_ m: String) { message = m }
    var errorDescription: String? { message }
}

/// Reports download progress without blocking anything.
private final class DownloadProgress: NSObject, URLSessionTaskDelegate, @unchecked Sendable {
    private let onChange: @Sendable (Double) -> Void
    private var observation: NSKeyValueObservation?

    init(_ onChange: @escaping @Sendable (Double) -> Void) { self.onChange = onChange }

    func urlSession(_ session: URLSession, didCreateTask task: URLSessionTask) {
        observation = task.progress.observe(\.fractionCompleted, options: [.new]) { [onChange] p, _ in
            onChange(p.fractionCompleted)
        }
    }
}
