import AppKit
import SwiftUI

/// Graphite palette from the design canvas. Each color has a light and a dark value.
enum Theme {
    static let bg = dynamic(light: 0xFFFFFF, dark: 0x1C1C1E)
    static let side = dynamic(light: 0xF7F7F6, dark: 0x19191B)
    static let raise = dynamic(light: 0xF0F0EE, dark: 0x29292B)
    static let hover = dynamic(light: 0xF6F6F5, dark: 0x232325)
    static let line = dynamic(light: 0xECECEA, dark: 0x2D2D30)
    static let text = dynamic(light: 0x1C1C1E, dark: 0xECECEA)
    static let muted = dynamic(light: 0x6B6B68, dark: 0xA1A19D)
    static let ink = dynamic(light: 0x2C2C2E, dark: 0xE6E6E3)
    static let inkOn = dynamic(light: 0xFFFFFF, dark: 0x1C1C1E)
    static let field = dynamic(light: 0xF1F1EF, dark: 0x2A2A2D)

    static let mono = Font.system(size: 11, design: .monospaced)

    private static func dynamic(light: Int, dark: Int) -> Color {
        Color(nsColor: NSColor(name: nil) { appearance in
            let isDark = appearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua
            return NSColor(hex: isDark ? dark : light)
        })
    }
}

extension NSColor {
    convenience init(hex: Int) {
        self.init(srgbRed: CGFloat((hex >> 16) & 0xFF) / 255, green: CGFloat((hex >> 8) & 0xFF) / 255,
                  blue: CGFloat(hex & 0xFF) / 255, alpha: 1)
    }
}

enum Appearance: String, CaseIterable, Identifiable {
    case system, light, dark
    var id: String { rawValue }
    var label: String { rawValue.capitalized }
    var scheme: ColorScheme? {
        switch self {
        case .system: nil
        case .light: .light
        case .dark: .dark
        }
    }
}

/// Cards and quiet buttons: a slight press, and a soft hover on a real pointer.
struct PressStyle: ButtonStyle {
    var selected = false
    var corner: CGFloat = 12

    func makeBody(configuration: Configuration) -> some View {
        PressBody(configuration: configuration, selected: selected, corner: corner)
    }
}

private struct PressBody: View {
    let configuration: ButtonStyleConfiguration
    let selected: Bool
    let corner: CGFloat
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var hovering = false

    var body: some View {
        configuration.label
            .background(
                RoundedRectangle(cornerRadius: corner, style: .continuous)
                    .fill(selected ? Theme.raise : (hovering ? Theme.hover : Color.clear))
            )
            .contentShape(RoundedRectangle(cornerRadius: corner, style: .continuous))
            .scaleEffect(configuration.isPressed && !reduceMotion ? 0.985 : 1)
            .animation(.easeOut(duration: 0.12), value: configuration.isPressed)
            .animation(.easeOut(duration: 0.15), value: hovering)
            .onHover { hovering = $0 }
    }
}
