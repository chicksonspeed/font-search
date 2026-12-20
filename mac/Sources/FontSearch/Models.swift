import Foundation

/// One font family in a list of results.
struct FontResult: Codable, Identifiable, Hashable {
    let id: Int
    let name: String
    let score: Double
    let matched: [String]
    let tags: [String: [String]]
    let description: String?
    let resembles: String?
    let styleCount: Int
    let weightMin: Int?
    let weightMax: Int?
    let hasItalic: Bool
    let isVariable: Bool
    let tagged: Bool
    let previewStyleId: Int?
    let previewPsName: String?
    let previewPath: String?
    let previewFaceIndex: Int?
    var favorite: Bool

    var preview: FontRef { FontRef(psName: previewPsName, path: previewPath) }

    /// Short hint under the preview: what matched, else the main kind.
    var hint: String {
        if !matched.isEmpty { return matched.prefix(2).joined(separator: " · ") }
        return tags["classification"]?.first ?? ""
    }
}

struct SearchResponse: Codable {
    let results: [FontResult]
}

struct ImageSearchResponse: Codable {
    let reading: String
    let facets: [String: [String]]
    let resembles: [String]
    let results: [FontResult]
}

struct StyleInfo: Codable, Identifiable, Hashable {
    let id: Int
    let path: String
    let faceIndex: Int
    let psName: String?
    let fullName: String?
    let styleName: String?
    let weight: Int?
    let italic: Int?

    var font: FontRef { FontRef(psName: psName, path: path) }
}

struct FamilyDetail: Codable, Identifiable {
    let id: Int
    let name: String
    let foundry: String?
    let styleCount: Int
    let weightMin: Int?
    let weightMax: Int?
    let axes: String?
    let swedish: Int?
    let description: String?
    let resembles: String?
    let taggedAt: String?
    let tags: [String: [String]]
    let styles: [StyleInfo]
    var favorite: Bool

    /// The style closest to Regular, used for the big name and the character set.
    var regular: StyleInfo? {
        styles.min { a, b in
            ((a.italic ?? 0), abs((a.weight ?? 400) - 400)) < ((b.italic ?? 0), abs((b.weight ?? 400) - 400))
        }
    }
}

struct RefreshStatus: Codable, Equatable {
    let state: String
    let message: String
    let done: Int
    let total: Int
    let generation: Int
    var busy: Bool { state != "idle" }
}

struct KindCount: Codable, Hashable {
    let name: String
    let count: Int
}

struct Library: Codable {
    let total: Int
    let tagged: Int
    let favorites: Int
    let kinds: [KindCount]
    let imageSearch: Bool
    let refresh: RefreshStatus
    let previewText: String
}

struct FontFolder: Codable, Identifiable, Hashable {
    let path: String
    let resolved: String
    let exists: Bool
    let system: Bool
    var id: String { resolved }
    var displayName: String { system ? "Fonts on this Mac" : (resolved as NSString).abbreviatingWithTildeInPath }
}

struct FoldersResponse: Codable {
    let folders: [FontFolder]
}

/// A font to draw with: its PostScript name, and the file to load it from if it isn't installed.
struct FontRef: Hashable {
    let psName: String?
    let path: String?
}

/// Facet names in the order the inspector shows them, with their labels.
let facetOrder: [(key: String, label: String)] = [
    ("classification", "Kind"), ("subclass", "Style"), ("mood", "Mood"), ("era", "Era"),
    ("genre", "Use"), ("features", "Shape"), ("extra", "Also"),
]
