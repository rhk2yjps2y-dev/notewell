import Foundation

enum AppMode: String {
    case none, server, onDevice
}

struct VisitSummary: Identifiable, Hashable {
    let id: String
    var label: String
    var template: String
    var createdAt: Date
    var hasNote: Bool

    var title: String { label.isEmpty ? "Untitled visit" : label }
}

struct Visit: Identifiable, Codable, Hashable {
    let id: String
    var label: String
    var template: String
    var transcript: String
    var note: String
    var createdAt: Date
    var updatedAt: Date

    var summary: VisitSummary {
        VisitSummary(id: id, label: label, template: template, createdAt: createdAt,
                     hasNote: !note.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
    }
}

struct NoteTemplateInfo: Identifiable, Hashable, Decodable {
    let id: String
    let name: String
    let description: String
}

/// A heading-delimited part of a note ("SUBJECTIVE", "PLAN", …) that can be copied on its own.
struct NoteSection: Identifiable, Hashable {
    let id: Int
    let title: String
    let text: String

    var displayTitle: String { String(title.prefix(1)) + title.dropFirst().lowercased() }

    /// Note headings are UPPERCASE lines (the prompt asks for that).
    static func parse(_ note: String) -> [NoteSection] {
        var sections: [(title: String, body: [String])] = []
        for line in note.components(separatedBy: "\n") {
            let trimmed = line.trimmingCharacters(in: .whitespaces)
            let heading = trimmed.hasSuffix(":") ? String(trimmed.dropLast()) : trimmed
            let isHeading = heading.range(of: #"^[A-Z][A-Z0-9 &/(),'-]{2,60}$"#, options: .regularExpression) != nil
                && !trimmed.hasPrefix("-") && !trimmed.hasPrefix("•")
            if isHeading {
                sections.append((heading, []))
            } else if !sections.isEmpty {
                sections[sections.count - 1].body.append(line)
            }
        }
        return sections.enumerated().map { i, s in
            let body = s.body.joined(separator: "\n").trimmingCharacters(in: .whitespacesAndNewlines)
            return NoteSection(id: i, title: s.title, text: "\(s.title)\n\(body)")
        }
    }
}

extension String {
    var wordCount: Int { split { $0.isWhitespace || $0.isNewline }.count }
    var isBlank: Bool { trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }
}
