import Foundation

/// Where visits live and how audio and notes are processed: a QuillBird server, or this device.
protocol VisitBackend: AnyObject {
    var mode: AppMode { get }
    func templates() async throws -> [NoteTemplateInfo]
    func listVisits() async throws -> [VisitSummary]
    func visit(id: String) async throws -> Visit
    func createVisit(template: String) async throws -> Visit
    func save(_ visit: Visit) async throws -> Visit
    func deleteVisit(id: String) async throws
    /// Transcribes the audio and appends the text to the visit's transcript.
    func transcribe(audio: URL, into visit: Visit) async throws -> Visit
    func generate(visit: Visit, template: String, instructions: String) async throws -> Visit
}

enum BackendError: LocalizedError {
    case signedOut
    case totpRequired(String)
    case finishSetupOnWeb(String)
    case message(String)

    var errorDescription: String? {
        switch self {
        case .signedOut: return "Your session ended. Please sign in again."
        case .totpRequired(let m), .finishSetupOnWeb(let m), .message(let m): return m
        }
    }
}
