import SwiftUI
import UIKit

enum Brand {
    static let defaultHex = "#1F5FD6"
    static let presets: [(name: String, hex: String)] = [
        ("Blue", "#1F5FD6"), ("Indigo", "#4F46E5"), ("Violet", "#7C3AED"), ("Teal", "#0F7C80"),
        ("Green", "#15803D"), ("Amber", "#B45309"), ("Rose", "#BE123C"), ("Graphite", "#3F3F46"),
    ]
    static let website = URL(string: "https://quillbird.github.io")!
    static let source = URL(string: "https://github.com/rhk2yjps2y-dev/quillbird")!
}

enum Pref {
    static let accentHex = "accentHex"
    static let theme = "theme"
    static let requireUnlock = "requireUnlock"
    static let retentionDays = "retentionDays"
    static let lastTemplate = "lastTemplate"
}

extension Color {
    init?(hex: String) {
        var text = hex.trimmingCharacters(in: .whitespaces)
        if text.hasPrefix("#") { text.removeFirst() }
        guard text.count == 6, let value = UInt32(text, radix: 16) else { return nil }
        self.init(
            red: Double((value >> 16) & 0xFF) / 255,
            green: Double((value >> 8) & 0xFF) / 255,
            blue: Double(value & 0xFF) / 255
        )
    }

    var hexString: String {
        var r: CGFloat = 0, g: CGFloat = 0, b: CGFloat = 0, a: CGFloat = 0
        UIColor(self).getRed(&r, green: &g, blue: &b, alpha: &a)
        let clamp = { (v: CGFloat) in Int((max(0, min(1, v)) * 255).rounded()) }
        return String(format: "#%02X%02X%02X", clamp(r), clamp(g), clamp(b))
    }
}

/// The app's logo tile, drawn in code so it follows the chosen accent color.
struct LogoMark: View {
    var size: CGFloat = 56
    @AppStorage(Pref.accentHex) private var accentHex = Brand.defaultHex

    var body: some View {
        Image("Logo")
            .resizable()
            .renderingMode(.original)
            .frame(width: size, height: size)
            .background(Color(hex: accentHex) ?? .blue)
            .clipShape(RoundedRectangle(cornerRadius: size * 0.28, style: .continuous))
            .accessibilityHidden(true)
    }
}

extension View {
    func card() -> some View {
        padding(16)
            .background(Color(.secondarySystemBackground), in: RoundedRectangle(cornerRadius: 18, style: .continuous))
    }
}
