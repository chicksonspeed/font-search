import AppKit
import CoreText
import SwiftUI

/// Makes library fonts drawable. Installed fonts work by PostScript name; fonts in other
/// folders are registered for this app only (nothing is installed system-wide).
enum FontRegistry {
    private static var registered = Set<String>()
    private static var unusable = Set<String>()
    private static let lock = NSLock()

    static func font(_ ref: FontRef, size: CGFloat) -> Font {
        guard let ps = ref.psName, !ps.isEmpty, ensure(ref) else {
            return .system(size: size * 0.8, weight: .regular, design: .serif)
        }
        return .custom(ps, fixedSize: size)
    }

    static func isAvailable(_ ref: FontRef) -> Bool { ensure(ref) }

    @discardableResult
    static func ensure(_ ref: FontRef) -> Bool {
        guard let ps = ref.psName, !ps.isEmpty else { return false }
        if NSFont(name: ps, size: 12) != nil { return true }
        guard let path = ref.path else { return false }
        lock.lock(); defer { lock.unlock() }
        if unusable.contains(path) { return false }
        if !registered.contains(path) {
            registered.insert(path)
            var error: Unmanaged<CFError>?
            CTFontManagerRegisterFontsForURL(URL(fileURLWithPath: path) as CFURL, .process, &error)
        }
        if NSFont(name: ps, size: 12) != nil { return true }
        unusable.insert(path)
        return false
    }
}
