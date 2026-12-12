import Foundation

/// Talks to a QuillBird server (the same API the web app uses). Transcription and note writing
/// happen on the server; nothing about a visit is stored on this device.
final class ServerBackend: VisitBackend {
    let mode: AppMode = .server
    let baseURL: URL
    private let session: URLSession
    private let decoder: JSONDecoder
    private let encoder = JSONEncoder()

    struct User: Decodable {
        let username: String
        let role: String
        let totpEnabled: Bool
        let mustChangePassword: Bool
        let mustEnroll2fa: Bool
    }

    struct AuthStatus: Decodable {
        let setupRequired: Bool
        let user: User?
    }

    init(baseURL: URL) {
        self.baseURL = baseURL
        // Ephemeral: the session cookie lives in memory only and nothing is cached on disk.
        let config = URLSessionConfiguration.ephemeral
        config.httpCookieAcceptPolicy = .onlyFromMainDocumentDomain
        config.requestCachePolicy = .reloadIgnoringLocalCacheData
        config.urlCache = nil
        config.timeoutIntervalForRequest = 300
        session = URLSession(configuration: config)
        decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        decoder.dateDecodingStrategy = .custom { decoder in
            let text = try decoder.singleValueContainer().decode(String.self)
            if let date = ServerBackend.parseDate(text) { return date }
            throw DecodingError.dataCorrupted(.init(codingPath: decoder.codingPath, debugDescription: "Bad date \(text)"))
        }
    }

    static func parseDate(_ text: String) -> Date? {
        let f = ISO8601DateFormatter()
        if let d = f.date(from: text) { return d }
        f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let d = f.date(from: text) { return d }
        // Naive timestamps are UTC on the server.
        return f.date(from: text + "Z") ?? ISO8601DateFormatter().date(from: text + "Z")
    }

    /// Accepts "clinic.example.org", "https://clinic.example.org/", etc. Requires HTTPS
    /// (plain HTTP is only allowed for a server on this device or the local network during testing).
    static func normalize(_ input: String) throws -> URL {
        var text = input.trimmingCharacters(in: .whitespacesAndNewlines)
        if text.isEmpty { throw BackendError.message("Enter your QuillBird server's address.") }
        if !text.contains("://") { text = "https://" + text }
        while text.hasSuffix("/") { text.removeLast() }
        guard let url = URL(string: text), let host = url.host, !host.isEmpty else {
            throw BackendError.message("That doesn't look like a web address.")
        }
        let local = host == "localhost" || host == "127.0.0.1" || host.hasSuffix(".local")
        guard url.scheme == "https" || (url.scheme == "http" && local) else {
            throw BackendError.message("For privacy the server must use HTTPS (https://…).")
        }
        return url
    }

    // MARK: Auth

    func status() async throws -> AuthStatus {
        try await request("GET", "/api/auth/status")
    }

    func login(username: String, password: String, totp: String) async throws -> User {
        struct Body: Encodable { let username, password, totp: String }
        struct Reply: Decodable { let user: User }
        let reply: Reply = try await request(
            "POST", "/api/auth/login", body: Body(username: username, password: password, totp: totp), authFailure: true)
        if reply.user.mustChangePassword || reply.user.mustEnroll2fa {
            throw BackendError.finishSetupOnWeb(
                "Your account needs a new password or two-step verification first. Sign in once at \(baseURL.host ?? "your server") in a browser to finish, then come back.")
        }
        return reply.user
    }

    func logout() async {
        _ = try? await raw("POST", "/api/auth/logout")
        session.configuration.httpCookieStorage?.removeCookies(since: .distantPast)
        await session.reset()
    }

    // MARK: VisitBackend

    private struct VisitDTO: Decodable {
        let id: String
        let label: String?
        let template: String?
        let transcript: String?
        let note: String?
        let createdAt: Date
        let updatedAt: Date?
        let hasNote: Bool?

        var visit: Visit {
            Visit(id: id, label: label ?? "", template: template ?? NoteTemplates.defaultID, transcript: transcript ?? "",
                  note: note ?? "", createdAt: createdAt, updatedAt: updatedAt ?? createdAt)
        }
        var summary: VisitSummary {
            VisitSummary(id: id, label: label ?? "", template: template ?? NoteTemplates.defaultID, createdAt: createdAt,
                         hasNote: hasNote ?? !(note ?? "").isBlank)
        }
    }

    func templates() async throws -> [NoteTemplateInfo] {
        try await request("GET", "/api/templates")
    }

    func listVisits() async throws -> [VisitSummary] {
        let list: [VisitDTO] = try await request("GET", "/api/visits")
        return list.map(\.summary)
    }

    func visit(id: String) async throws -> Visit {
        let dto: VisitDTO = try await request("GET", "/api/visits/\(id)")
        return dto.visit
    }

    func createVisit(template: String) async throws -> Visit {
        struct Body: Encodable { let label: String; let template: String; let transcript: String }
        let dto: VisitDTO = try await request("POST", "/api/visits", body: Body(label: "", template: template, transcript: ""))
        return dto.visit
    }

    func save(_ visit: Visit) async throws -> Visit {
        struct Body: Encodable { let label, template, transcript, note: String }
        let dto: VisitDTO = try await request(
            "PATCH", "/api/visits/\(visit.id)",
            body: Body(label: visit.label, template: visit.template, transcript: visit.transcript, note: visit.note))
        return dto.visit
    }

    func deleteVisit(id: String) async throws {
        _ = try await raw("DELETE", "/api/visits/\(id)")
    }

    func transcribe(audio: URL, into visit: Visit) async throws -> Visit {
        let boundary = "QuillBird-\(UUID().uuidString)"
        var body = Data()
        let name = audio.lastPathComponent
        body.append("--\(boundary)\r\nContent-Disposition: form-data; name=\"audio\"; filename=\"\(name)\"\r\nContent-Type: audio/mp4\r\n\r\n".data(using: .utf8)!)
        body.append(try Data(contentsOf: audio))
        body.append("\r\n--\(boundary)--\r\n".data(using: .utf8)!)
        let data = try await raw("POST", "/api/visits/\(visit.id)/transcribe", body: body,
                                 contentType: "multipart/form-data; boundary=\(boundary)")
        return try decoder.decode(VisitDTO.self, from: data).visit
    }

    func generate(visit: Visit, template: String, instructions: String) async throws -> Visit {
        struct Body: Encodable { let template: String; let instructions: String }
        let dto: VisitDTO = try await request(
            "POST", "/api/visits/\(visit.id)/generate", body: Body(template: template, instructions: instructions))
        return dto.visit
    }

    // MARK: HTTP

    private func request<T: Decodable>(_ method: String, _ path: String, authFailure: Bool = false) async throws -> T {
        let data = try await raw(method, path, authFailure: authFailure)
        return try decoder.decode(T.self, from: data)
    }

    private func request<T: Decodable, B: Encodable>(
        _ method: String, _ path: String, body: B, authFailure: Bool = false
    ) async throws -> T {
        let data = try await raw(method, path, body: try encoder.encode(body), contentType: "application/json",
                                 authFailure: authFailure)
        return try decoder.decode(T.self, from: data)
    }

    private func raw(
        _ method: String, _ path: String, body: Data? = nil, contentType: String? = nil, authFailure: Bool = false
    ) async throws -> Data {
        var req = URLRequest(url: baseURL.appendingPathComponent(path))
        req.httpMethod = method
        req.setValue("application/json", forHTTPHeaderField: "Accept")
        if let contentType { req.setValue(contentType, forHTTPHeaderField: "Content-Type") }
        req.httpBody = body
        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: req)
        } catch let error as URLError {
            switch error.code {
            case .notConnectedToInternet, .networkConnectionLost:
                throw BackendError.message("You're offline. Check your connection and try again.")
            case .cannotFindHost, .cannotConnectToHost, .dnsLookupFailed:
                throw BackendError.message("Couldn't reach \(baseURL.host ?? "the server"). Check the address.")
            case .serverCertificateUntrusted, .serverCertificateHasBadDate, .serverCertificateNotYetValid,
                 .serverCertificateHasUnknownRoot, .secureConnectionFailed:
                throw BackendError.message("The server's HTTPS certificate isn't trusted, so QuillBird won't connect.")
            case .timedOut:
                throw BackendError.message("The server took too long to answer. Try again.")
            default:
                throw BackendError.message(error.localizedDescription)
            }
        }
        guard let http = response as? HTTPURLResponse else { throw BackendError.message("Unexpected server response.") }
        if (200..<300).contains(http.statusCode) { return data }
        throw parseError(status: http.statusCode, data: data, authFailure: authFailure)
    }

    private func parseError(status: Int, data: Data, authFailure: Bool) -> BackendError {
        var message = "The server returned an error (\(status))."
        var code: String?
        var totpRequired = false
        if let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
            totpRequired = json["totp_required"] as? Bool ?? false
            switch json["detail"] {
            case let text as String:
                message = text
            case let obj as [String: Any]:
                message = obj["message"] as? String ?? message
                code = obj["code"] as? String
            case let list as [[String: Any]]:
                message = list.compactMap { $0["msg"] as? String }.first ?? message
            default: break
            }
        }
        if status == 401 && !authFailure { return .signedOut }
        if totpRequired { return .totpRequired(message) }
        if code == "password_change_required" || code == "2fa_required" {
            return .finishSetupOnWeb(message + " Finish this in a browser at \(baseURL.host ?? "your server"), then sign in again.")
        }
        return .message(message)
    }
}
