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
    /// Vibe Search only: which tags and facts matched, and which directions it fits.
    let why: String?
    let directions: [String]?

    var preview: FontRef { FontRef(psName: previewPsName, path: previewPath) }

    /// Short hint under the preview: what matched, else the main kind.
    var hint: String {
        if !matched.isEmpty { return matched.prefix(2).joined(separator: " · ") }
        return tags["classification"]?.first ?? ""
    }
}

struct SearchResponse: Codable {
    let results: [FontResult]
    let understood: Understood?
}

/// What a plain search made of the words: tags it found, and words it doesn't know.
struct Understood: Codable, Equatable {
    let values: [String]?
    let excluded: [String]?
    let leftover: [String]?
    let terms: [String]?
    let unknown: [String]?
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
    let vibe: VibeSettings?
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


// MARK: Vibe Search

struct VibeSettings: Codable, Equatable {
    var vibeEnabled: Bool
    var vibeConsent: Bool
    var vibeCache: Bool
    var vibeHistory: Bool
    let model: String?
    let notice: String?
    let cached: Int?
    let semantic: Bool?
}

struct VibeIntent: Codable {
    let mode: String
    let coverage: Double
    let reasons: [String]
    let fontName: String?
    let vibeAvailable: Bool?
    let consent: Bool?
}

struct VibeAttribute: Codable, Hashable, Identifiable {
    let value: String
    let weight: Double
    let kind: String          // "want" or "avoid"
    let locked: Bool
    let source: String        // "ai" or "user"
    let hard: Bool?
    var id: String { value }
    var avoid: Bool { kind == "avoid" }

    /// Importance as words, so nobody has to think in decimals.
    var importance: String {
        switch weight {
        case 0.85...: "Essential"
        case 0.6..<0.85: "Strong"
        case 0.35..<0.6: "Some"
        default: "A little"
        }
    }
}

struct VibeDirection: Codable, Identifiable, Hashable {
    let id: String
    let title: String
    let description: String
    let visualReference: String
    let semanticQuery: String
    let attributes: [VibeAttribute]
    let concepts: [String]
    let results: [FontResult]?

    var wants: [VibeAttribute] { attributes.filter { !$0.avoid } }
    var avoids: [VibeAttribute] { attributes.filter { $0.avoid } }
}

struct VibeInterpretation: Codable, Hashable {
    let intent: String
    let originalQuery: String
    let vibePrompt: String
    let summary: String
    let visualReferences: [String]
    let mood: [String]
    let explicitConstraints: [String]
}

struct VibeConstraints: Codable, Hashable {
    let applied: [String]
    let unsupported: [String]
    let exclude: [String]
}

struct VibeErrorInfo: Codable, Hashable {
    let code: String
    let message: String
}

/// Everything one Vibe request returns: the session, or a plain-search fallback with the reason.
struct VibeResponse: Codable {
    let ok: Bool
    let error: VibeErrorInfo?
    let fallback: Bool?
    let requestId: Int?
    let id: String?
    let version: Int?
    let query: String?
    let cached: Bool?
    let interpretation: VibeInterpretation?
    let directions: [VibeDirection]?
    let canUndo: Bool?
    let canRedo: Bool?
    let refinements: [String]?
    let warnings: [String]?
    let edited: Bool?
    let constraints: VibeConstraints?
    let results: [FontResult]?
    let emptyReason: String?
    let understood: Understood?
    let problems: [String]?

    var isSession: Bool { id != nil && interpretation != nil }
}

// MARK: Tags and keywords

struct TagCount: Codable, Hashable, Identifiable {
    let value: String
    let count: Int
    var id: String { value }
}

struct FacetTags: Codable, Hashable, Identifiable {
    let facet: String
    let values: [TagCount]
    var id: String { facet }
}

struct Keyword: Codable, Hashable, Identifiable {
    let word: String
    let values: [String]
    var id: String { word }
}

struct Vocab: Codable {
    let facets: [FacetTags]
    let extra: [TagCount]
    let keywords: [Keyword]
    let synonymCount: Int
}

let facetLabels: [String: String] = Dictionary(uniqueKeysWithValues: facetOrder.map { ($0.key, $0.label) })
