import AppKit
import Foundation

/// Talks to the Python engine (`fontsearch serve`) on localhost.
/// Reuses a running engine, or starts one and stops it again when the app quits.
final class Engine {
    enum Failure: LocalizedError {
        case notInstalled
        case didNotStart(String)
        case http(Int, String)

        var errorDescription: String? {
            switch self {
            case .notInstalled:
                return "Font Search can't find its search engine. Download Font Search again and drag it to Applications."
            case .didNotStart(let log):
                return "The Font Search engine did not start. \(log)"
            case .http(let code, let detail):
                return detail.isEmpty ? "The engine answered with error \(code)." : detail
            }
        }
    }

    private(set) var baseURL: URL?
    private var child: Process?
    private let decoder: JSONDecoder = {
        let d = JSONDecoder()
        d.keyDecodingStrategy = .convertFromSnakeCase
        return d
    }()

    static let dataHome = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/Application Support/FontSearch")

    /// The Python engine bundled inside the app (Contents/Resources/engine).
    static var bundledPython: URL? {
        guard let res = Bundle.main.resourceURL else { return nil }
        let py = res.appendingPathComponent("engine/python/bin/python3")
        return FileManager.default.isExecutableFile(atPath: py.path) ? py : nil
    }

    /// An engine installed separately (the older Terminal installer), used when running from source.
    static var executable: URL? {
        let home = FileManager.default.homeDirectoryForCurrentUser.path
        for path in ["\(home)/.local/bin/fontsearch", "/opt/homebrew/bin/fontsearch", "/usr/local/bin/fontsearch"]
        where FileManager.default.isExecutableFile(atPath: path) {
            return URL(fileURLWithPath: path)
        }
        return nil
    }

    // MARK: Connecting

    func connect() async throws {
        if let url = runningURL(), await apiVersion(url) == Self.api {
            baseURL = url
            return
        }
        let p = Process()
        if let py = Self.bundledPython {
            Self.clearQuarantine(py.deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent())
            p.executableURL = py
            p.arguments = ["-m", "fontsearch.cli", "serve", "--refresh"]
        } else if let exe = Self.executable {
            p.executableURL = exe
            p.arguments = ["serve", "--refresh"]
        } else {
            throw Failure.notInstalled
        }
        var env = ProcessInfo.processInfo.environment
        env["PYTHONNOUSERSITE"] = "1"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["FONTSEARCH_NO_KEYCHAIN"] = "1"   // the app reads the Keychain and passes the key on
        if let key = Keychain.readKey() { env["ANTHROPIC_API_KEY"] = key }
        p.environment = env

        try? FileManager.default.createDirectory(at: Self.dataHome, withIntermediateDirectories: true)
        let logURL = Self.dataHome.appendingPathComponent("server.log")
        if !FileManager.default.fileExists(atPath: logURL.path) {
            FileManager.default.createFile(atPath: logURL.path, contents: nil)
        }
        let log = try FileHandle(forWritingTo: logURL)
        log.seekToEndOfFile()
        p.standardOutput = log
        p.standardError = log
        try p.run()
        child = p

        for _ in 0..<200 {
            try await Task.sleep(nanoseconds: 150_000_000)
            if let url = runningURL(), await apiVersion(url) == Self.api {
                baseURL = url
                return
            }
            if !p.isRunning { break }
        }
        let tail = (try? String(contentsOf: logURL, encoding: .utf8))?.split(separator: "\n").suffix(3).joined(separator: " ") ?? ""
        throw Failure.didNotStart(tail)
    }

    static let api = 3

    /// A downloaded app's files carry a quarantine flag. Once the person has opened the app,
    /// clear it from the bundled engine so macOS doesn't block its helper processes.
    private static func clearQuarantine(_ root: URL) {
        guard let walker = FileManager.default.enumerator(at: root, includingPropertiesForKeys: nil) else { return }
        removexattr(root.path, "com.apple.quarantine", XATTR_NOFOLLOW)
        for case let url as URL in walker {
            removexattr(url.path, "com.apple.quarantine", XATTR_NOFOLLOW)
        }
    }

    /// The engine process this app started, if any (the updater waits for it to stop).
    var childPID: Int32? { child.map { $0.processIdentifier } }

    /// Stop the engine if this app started it.
    func shutdown() {
        if let child, child.isRunning { child.interrupt() }
    }

    private func runningURL() -> URL? {
        let file = Self.dataHome.appendingPathComponent("server.json")
        guard let data = try? Data(contentsOf: file),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let s = json["url"] as? String else { return nil }
        return URL(string: s)
    }

    /// The API version of a running engine, or nil if none answers.
    private func apiVersion(_ url: URL) async -> Int? {
        var req = URLRequest(url: url.appendingPathComponent("api/library"))
        req.timeoutInterval = 2
        guard let (data, resp) = try? await URLSession.shared.data(for: req),
              (resp as? HTTPURLResponse)?.statusCode == 200,
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return nil }
        return json["api"] as? Int ?? 1
    }

    // MARK: Requests

    private func request(_ path: String, query: [URLQueryItem] = [], method: String = "GET",
                         json: [String: Any]? = nil) throws -> URLRequest {
        guard let base = baseURL else { throw Failure.didNotStart("") }
        var comps = URLComponents(url: base.appendingPathComponent(path), resolvingAgainstBaseURL: false)!
        if !query.isEmpty { comps.queryItems = query }
        var req = URLRequest(url: comps.url!)
        req.httpMethod = method
        req.timeoutInterval = 120
        if method != "GET" { req.setValue("1", forHTTPHeaderField: "X-Font-Search") }
        if let json {
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
            req.httpBody = try JSONSerialization.data(withJSONObject: json)
        }
        return req
    }

    private func post<T: Decodable>(_ path: String, _ json: [String: Any] = [:], as type: T.Type) async throws -> T {
        try await send(request(path, method: "POST", json: json), as: type)
    }

    private func send<T: Decodable>(_ req: URLRequest, as: T.Type) async throws -> T {
        let (data, resp) = try await URLSession.shared.data(for: req)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? 0
        guard (200..<300).contains(code) else {
            let detail = (try? JSONSerialization.jsonObject(with: data) as? [String: Any])?["detail"] as? String
            throw Failure.http(code, detail ?? "")
        }
        return try decoder.decode(T.self, from: data)
    }

    func library() async throws -> Library {
        try await send(request("api/library"), as: Library.self)
    }

    func search(_ text: String, filters: SearchFilters, limit: Int = 5000) async throws -> SearchResponse {
        var q = [URLQueryItem(name: "q", value: text), URLQueryItem(name: "limit", value: String(limit))]
        q += filters.queryItems
        return try await send(request("api/search", query: q), as: SearchResponse.self)
    }

    // MARK: Vibe Search

    func vibeIntent(_ text: String) async throws -> VibeIntent {
        try await send(request("api/vibe/intent", query: [URLQueryItem(name: "q", value: text)]), as: VibeIntent.self)
    }

    func vibeInterpret(_ text: String, filters: SearchFilters, regenerate: Bool = false, requestId: Int) async throws -> VibeResponse {
        try await post("api/vibe/interpret", ["query": text, "filters": filters.json, "regenerate": regenerate,
                                              "request_id": requestId], as: VibeResponse.self)
    }

    func vibeRefine(_ session: String, instruction: String, direction: String?, combine: [String]? = nil,
                    brief: String? = nil, requestId: Int) async throws -> VibeResponse {
        var body: [String: Any] = ["session_id": session, "instruction": instruction, "request_id": requestId]
        if let direction { body["direction"] = direction }
        if let combine { body["combine"] = combine }
        if let brief { body["brief"] = brief }
        return try await post("api/vibe/refine", body, as: VibeResponse.self)
    }

    func vibeEdit(_ session: String, ops: [[String: Any]], filters: SearchFilters? = nil, requestId: Int) async throws -> VibeResponse {
        var body: [String: Any] = ["session_id": session, "ops": ops, "request_id": requestId]
        if let filters { body["filters"] = filters.json }
        return try await post("api/vibe/search", body, as: VibeResponse.self)
    }

    func vibeStep(_ action: String, _ session: String, requestId: Int) async throws -> VibeResponse {
        try await post("api/vibe/\(action)", ["session_id": session, "request_id": requestId], as: VibeResponse.self)
    }

    func vibeSettings() async throws -> VibeSettings {
        try await send(request("api/vibe/settings"), as: VibeSettings.self)
    }

    func setVibeSettings(_ changes: [String: Bool]) async throws -> VibeSettings {
        try await post("api/vibe/settings", changes, as: VibeSettings.self)
    }

    func clearVibeCache() async throws {
        struct R: Decodable { let cleared: Int }
        _ = try await post("api/vibe/cache/clear", as: R.self)
    }

    func saveDirectionKeyword(_ session: String, direction: String, word: String) async throws -> Keyword {
        try await post("api/vibe/keyword", ["session_id": session, "direction": direction, "word": word], as: Keyword.self)
    }

    // MARK: Tags and keywords

    func vocab() async throws -> Vocab {
        try await send(request("api/vocab"), as: Vocab.self)
    }

    func saveKeyword(_ word: String, values: [String]) async throws -> Keyword {
        try await post("api/keywords", ["word": word, "values": values], as: Keyword.self)
    }

    func deleteKeyword(_ word: String) async throws {
        struct R: Decodable { let ok: Bool }
        _ = try await post("api/keywords/delete", ["word": word], as: R.self)
    }

    func family(_ id: Int) async throws -> FamilyDetail {
        try await send(request("api/family/\(id)"), as: FamilyDetail.self)
    }

    func editTags(_ id: Int, add: [(String, String)] = [], remove: [(String, String)] = []) async throws {
        let body: [String: Any] = ["add": add.map { [$0.0, $0.1] }, "remove": remove.map { [$0.0, $0.1] }]
        _ = try await send(request("api/family/\(id)/tags", method: "PATCH", json: body), as: [String: [String]].self)
    }

    func setFavorite(_ id: Int, _ on: Bool) async throws {
        struct R: Decodable { let favorite: Bool }
        _ = try await send(request("api/family/\(id)/favorite", method: "POST", json: ["on": on]), as: R.self)
    }

    func setKey(_ key: String) async throws {
        struct R: Decodable { let ok: Bool }
        _ = try await send(request("api/key", method: "POST", json: ["key": key]), as: R.self)
    }

    func folders() async throws -> [FontFolder] {
        try await send(request("api/folders"), as: FoldersResponse.self).folders
    }

    func editFolders(add: [String] = [], remove: [String] = [], refresh: Bool = true) async throws -> [FontFolder] {
        let body: [String: Any] = ["add": add, "remove": remove, "refresh": refresh]
        return try await send(request("api/folders", method: "POST", json: body), as: FoldersResponse.self).folders
    }

    func refresh() async throws {
        _ = try await send(request("api/refresh", method: "POST"), as: RefreshStatus.self)
    }

    func imageSearch(_ data: Data, mime: String, note: String) async throws -> ImageSearchResponse {
        var req = try request("api/search/image", method: "POST")
        let boundary = "fontsearch-\(UUID().uuidString)"
        req.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        var body = Data()
        func field(_ name: String, _ value: String) {
            body.append("--\(boundary)\r\nContent-Disposition: form-data; name=\"\(name)\"\r\n\r\n\(value)\r\n".data(using: .utf8)!)
        }
        field("note", note)
        field("limit", "120")
        let ext = mime == "image/jpeg" ? "jpg" : "png"
        body.append("--\(boundary)\r\nContent-Disposition: form-data; name=\"file\"; filename=\"image.\(ext)\"\r\nContent-Type: \(mime)\r\n\r\n".data(using: .utf8)!)
        body.append(data)
        body.append("\r\n--\(boundary)--\r\n".data(using: .utf8)!)
        req.httpBody = body
        return try await send(req, as: ImageSearchResponse.self)
    }
}

struct SearchFilters: Equatable {
    var italic = false
    var variable = false
    var mono = false
    var swedish = false
    var kind: String?
    var favorites = false
    var recent = false

    var queryItems: [URLQueryItem] {
        var q: [URLQueryItem] = []
        if italic { q.append(.init(name: "italic", value: "true")) }
        if variable { q.append(.init(name: "variable", value: "true")) }
        if mono { q.append(.init(name: "mono", value: "true")) }
        if swedish { q.append(.init(name: "swedish", value: "true")) }
        if let kind { q.append(.init(name: "kind", value: kind)) }
        if favorites { q.append(.init(name: "favorites", value: "true")) }
        if recent { q.append(.init(name: "recent", value: "true")) }
        return q
    }

    var activeCount: Int { [italic, variable, mono, swedish].filter { $0 }.count }

    /// The same filters for a Vibe request body.
    var json: [String: Any] {
        var d: [String: Any] = ["italic": italic, "variable": variable, "mono": mono, "swedish": swedish,
                                "favorites": favorites]
        if let kind { d["kind"] = kind }
        return d
    }
}
