import Foundation
#if canImport(FoundationModels)
import FoundationModels
#endif

/// Writes the note with Apple Intelligence's on-device foundation model (iOS 26 or later on an
/// Apple Intelligence capable device). Nothing is sent to a server.
enum OnDeviceNoteWriter {
    /// nil when the model can be used; otherwise a sentence explaining why not.
    static var unavailableReason: String? {
        #if canImport(FoundationModels)
        if #available(iOS 26.0, *) {
            switch SystemLanguageModel.default.availability {
            case .available:
                return nil
            case .unavailable(.deviceNotEligible):
                return "This device doesn't support Apple Intelligence, so notes can't be written on it. You can still transcribe here, or connect to a QuillBird server."
            case .unavailable(.appleIntelligenceNotEnabled):
                return "Turn on Apple Intelligence in Settings › Apple Intelligence & Siri to write notes on this device."
            case .unavailable(.modelNotReady):
                return "Apple Intelligence is still getting ready (downloading). Try again in a little while."
            case .unavailable:
                return "Apple Intelligence isn't available right now."
            }
        }
        #endif
        return "Writing notes on this device needs iOS 26 or later with Apple Intelligence. You can still transcribe here, or connect to a QuillBird server."
    }

    /// The on-device model has a small context window (about 4,000 tokens), so long transcripts
    /// are first condensed into clinical facts, chunk by chunk.
    static let directLimit = 6_000
    static let chunkSize = 5_000

    static func write(transcript: String, templateID: String, instructions: String) async throws -> String {
        if let reason = unavailableReason { throw BackendError.message(reason) }
        #if canImport(FoundationModels)
        if #available(iOS 26.0, *) {
            do {
                var source = transcript.trimmingCharacters(in: .whitespacesAndNewlines)
                if source.count > directLimit {
                    var facts: [String] = []
                    for chunk in chunks(of: source, size: chunkSize) {
                        try Task.checkCancellation()
                        let session = LanguageModelSession(instructions: NoteTemplates.condensePrompt)
                        let reply = try await session.respond(
                            to: "<transcript_part>\n\(chunk)\n</transcript_part>",
                            options: GenerationOptions(temperature: 0.1))
                        facts.append(reply.content)
                    }
                    source = "(Condensed from a long visit.)\n" + facts.joined(separator: "\n")
                }
                let session = LanguageModelSession(instructions: NoteTemplates.systemPrompt)
                let prompt = NoteTemplates.userPrompt(templateID: templateID, transcript: source, extra: instructions)
                let reply = try await session.respond(to: prompt, options: GenerationOptions(temperature: 0.2))
                return clean(reply.content)
            } catch let error as CancellationError {
                throw error
            } catch {
                throw BackendError.message(friendly(error))
            }
        }
        #endif
        throw BackendError.message("Writing notes on this device needs iOS 26 or later.")
    }

    /// Splits on sentence or line boundaries near `size` characters.
    static func chunks(of text: String, size: Int) -> [String] {
        var result: [String] = []
        var current = ""
        let sentences = text.components(separatedBy: CharacterSet(charactersIn: ".?!\n")).map {
            $0.trimmingCharacters(in: .whitespaces)
        }.filter { !$0.isEmpty }
        for sentence in sentences {
            if current.count + sentence.count + 2 > size, !current.isEmpty {
                result.append(current)
                current = ""
            }
            current += (current.isEmpty ? "" : ". ") + sentence
        }
        if !current.isEmpty { result.append(current) }
        return result
    }

    /// The prompt asks for plain text, but strip Markdown just in case.
    static func clean(_ text: String) -> String {
        text.replacingOccurrences(of: "**", with: "")
            .components(separatedBy: "\n")
            .map { line -> String in
                guard line.hasPrefix("#") else { return line }
                return String(line.drop { $0 == "#" }).trimmingCharacters(in: .whitespaces)
            }
            .joined(separator: "\n")
            .trimmingCharacters(in: .whitespacesAndNewlines)
    }

    static func friendly(_ error: Error) -> String {
        let text = String(describing: error)
        if text.contains("exceededContextWindowSize") {
            return "This visit is too long for the on-device model. Try shortening the transcript."
        }
        if text.contains("guardrailViolation") {
            return "Apple's on-device model declined to write this note (its safety filter was triggered). Try again, or write the note by hand."
        }
        if text.contains("unsupportedLanguageOrLocale") {
            return "The on-device model doesn't support this language yet."
        }
        if text.contains("rateLimited") || text.contains("concurrentRequests") {
            return "The on-device model is busy. Try again in a moment."
        }
        return "The on-device model couldn't write the note: \(error.localizedDescription)"
    }
}
