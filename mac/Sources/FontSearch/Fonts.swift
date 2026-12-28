import AppKit
import CoreText
import Observation
import SwiftUI

/// Bumps when fonts finish loading, so the cards that wait for them draw again.
@MainActor
@Observable
final class FontLoads {
    static let shared = FontLoads()
    var generation = 0
}

/// Makes library fonts drawable. Installed fonts work by PostScript name; fonts in other
/// folders are registered for this app only (nothing is installed system-wide).
///
/// Registering reads the font file, and that can take a long time: a file still in iCloud,
/// a slow disk, or macOS asking permission for a folder such as Downloads. So it happens on
/// a background queue. Until a font is ready its card draws in a neutral serif.
@MainActor
enum FontRegistry {
    private enum State { case loading, ready, unusable }
    private static var state: [String: State] = [:]
    /// A few files at a time: enough to fill a screen quickly, without a thread per waiting file.
    private static let queue: OperationQueue = {
        let q = OperationQueue()
        q.name = "fontsearch.font-registration"
        q.maxConcurrentOperationCount = 4
        q.qualityOfService = .userInitiated
        return q
    }()
    private static var bumpPending = false

    static func font(_ ref: FontRef, size: CGFloat) -> Font {
        _ = FontLoads.shared.generation   // redraw when fonts finish loading
        guard let ps = ref.psName, !ps.isEmpty, ensure(ref) else {
            return .system(size: size * 0.8, weight: .regular, design: .serif)
        }
        return .custom(ps, fixedSize: size)
    }

    static func isAvailable(_ ref: FontRef) -> Bool { ensure(ref) }

    /// True when the font can be drawn now. Otherwise starts loading it, at most once per file.
    @discardableResult
    static func ensure(_ ref: FontRef) -> Bool {
        guard let ps = ref.psName, !ps.isEmpty else { return false }
        let key = ref.path ?? ps
        switch state[key] {
        case .ready: return true
        case .loading, .unusable: return false
        case nil: break
        }
        if NSFont(name: ps, size: 12) != nil {
            state[key] = .ready
            return true
        }
        guard let path = ref.path else {
            state[key] = .unusable
            return false
        }
        state[key] = .loading
        queue.addOperation {
            // Open the file ourselves first. If macOS has to ask permission for its folder, or
            // download it from iCloud, the wait happens here, outside CoreText's font lock,
            // so the rest of the window keeps drawing.
            let fd = open(path, O_RDONLY)
            guard fd >= 0 else {
                DispatchQueue.main.async { MainActor.assumeIsolated { state[key] = .unusable; scheduleBump() } }
                return
            }
            close(fd)
            var error: Unmanaged<CFError>?
            CTFontManagerRegisterFontsForURL(URL(fileURLWithPath: path) as CFURL, .process, &error)
            DispatchQueue.main.async {
                MainActor.assumeIsolated {
                    state[key] = NSFont(name: ps, size: 12) != nil ? .ready : .unusable
                    scheduleBump()
                }
            }
        }
        return false
    }

    /// Many fonts finish at once while scrolling; redraw once per short moment, not once per font.
    private static func scheduleBump() {
        guard !bumpPending else { return }
        bumpPending = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.05) {
            MainActor.assumeIsolated {
                bumpPending = false
                FontLoads.shared.generation += 1
            }
        }
    }
}
