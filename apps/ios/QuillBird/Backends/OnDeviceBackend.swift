import Foundation

/// Stores visits in a single JSON file protected by iOS Data Protection (encrypted with a key tied
/// to the device passcode, unreadable while the device is locked) and excluded from backups.
final class LocalStore: @unchecked Sendable {
    private let lock = NSLock()
    private let fileURL: URL
    private var cache: [String: Visit]?

    init() {
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("QuillBird", isDirectory: true)
        fileURL = base.appendingPathComponent("visits.json")
    }

    private func load() throws -> [String: Visit] {
        if let cache { return cache }
        guard FileManager.default.fileExists(atPath: fileURL.path) else { cache = [:]; return [:] }
        let data = try Data(contentsOf: fileURL)
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .iso8601
        let list = try decoder.decode([Visit].self, from: data)
        let dict = Dictionary(list.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
        cache = dict
        return dict
    }

    private func persist(_ visits: [String: Visit]) throws {
        let dir = fileURL.deletingLastPathComponent()
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true,
                                                attributes: [.protectionKey: FileProtectionType.complete])
        var dirURL = dir
        var values = URLResourceValues()
        values.isExcludedFromBackup = true
        try? dirURL.setResourceValues(values)

        let encoder = JSONEncoder()
        encoder.dateEncodingStrategy = .iso8601
        let data = try encoder.encode(Array(visits.values))
        try data.write(to: fileURL, options: [.atomic, .completeFileProtection])
        var fileURLCopy = fileURL
        try? fileURLCopy.setResourceValues(values)
        cache = visits
    }

    func all() throws -> [Visit] {
        lock.lock(); defer { lock.unlock() }
        return try load().values.sorted { $0.createdAt > $1.createdAt }
    }

    func get(_ id: String) throws -> Visit? {
        lock.lock(); defer { lock.unlock() }
        return try load()[id]
    }

    func put(_ visit: Visit) throws {
        lock.lock(); defer { lock.unlock() }
        var visits = try load()
        visits[visit.id] = visit
        try persist(visits)
    }

    func remove(_ id: String) throws {
        lock.lock(); defer { lock.unlock() }
        var visits = try load()
        visits[id] = nil
        try persist(visits)
    }

    /// Deletes visits older than `days` (0 keeps everything). Returns how many were removed.
    @discardableResult
    func purge(olderThan days: Int) throws -> Int {
        guard days > 0 else { return 0 }
        lock.lock(); defer { lock.unlock() }
        let cutoff = Date().addingTimeInterval(-Double(days) * 86_400)
        var visits = try load()
        let old = visits.values.filter { $0.createdAt < cutoff }.map(\.id)
        guard !old.isEmpty else { return 0 }
        for id in old { visits[id] = nil }
        try persist(visits)
        return old.count
    }

    func eraseAll() {
        lock.lock(); defer { lock.unlock() }
        try? FileManager.default.removeItem(at: fileURL.deletingLastPathComponent())
        cache = [:]
    }
}

/// Everything happens on this iPhone or iPad: Apple's on-device speech recognition for the
/// transcript and Apple Intelligence (the on-device foundation model) for the note.
final class OnDeviceBackend: VisitBackend {
    let mode: AppMode = .onDevice
    let store: LocalStore

    init(store: LocalStore = LocalStore()) {
        self.store = store
    }

    func templates() async throws -> [NoteTemplateInfo] {
        NoteTemplates.all.map(\.info)
    }

    func listVisits() async throws -> [VisitSummary] {
        let days = UserDefaults.standard.object(forKey: Pref.retentionDays) as? Int ?? 30
        try store.purge(olderThan: days)
        return try store.all().map(\.summary)
    }

    func visit(id: String) async throws -> Visit {
        guard let visit = try store.get(id) else { throw BackendError.message("That visit no longer exists.") }
        return visit
    }

    func createVisit(template: String) async throws -> Visit {
        let now = Date()
        let visit = Visit(id: UUID().uuidString.lowercased(), label: "", template: template, transcript: "",
                          note: "", createdAt: now, updatedAt: now)
        try store.put(visit)
        return visit
    }

    func save(_ visit: Visit) async throws -> Visit {
        var copy = visit
        copy.updatedAt = Date()
        try store.put(copy)
        return copy
    }

    func deleteVisit(id: String) async throws {
        try store.remove(id)
    }

    func transcribe(audio: URL, into visit: Visit) async throws -> Visit {
        let text = try await OnDeviceTranscriber.transcribe(fileURL: audio)
        guard let current = try store.get(visit.id) else { throw BackendError.message("That visit no longer exists.") }
        var updated = current
        updated.transcript = current.transcript.isBlank ? text : current.transcript + "\n" + text
        return try await save(updated)
    }

    func generate(visit: Visit, template: String, instructions: String) async throws -> Visit {
        guard !visit.transcript.isBlank else { throw BackendError.message("This visit has no transcript yet.") }
        let note = try await OnDeviceNoteWriter.write(transcript: visit.transcript, templateID: template,
                                                      instructions: instructions)
        var updated = (try store.get(visit.id)) ?? visit
        updated.note = note
        updated.template = template
        return try await save(updated)
    }
}
