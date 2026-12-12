import Foundation
import Observation

/// Holds the visit being edited, saves changes shortly after typing stops, and runs recording,
/// transcription and note generation.
@Observable
@MainActor
final class VisitEditor {
    enum SaveState: Equatable { case saved, pending, saving, failed }
    enum Work: Equatable { case none, transcribing, writing }

    var visit: Visit {
        didSet { if visit != lastSaved { scheduleSave() } }
    }
    var instructions = ""
    var consent = false
    private(set) var saveState: SaveState = .saved
    private(set) var work: Work = .none
    let recorder = Recorder()

    private let backend: VisitBackend
    private weak var app: AppModel?
    private var lastSaved: Visit
    private var saveTask: Task<Void, Never>?

    init(visit: Visit, backend: VisitBackend, app: AppModel) {
        self.visit = visit
        self.lastSaved = visit
        self.backend = backend
        self.app = app
    }

    var isBusy: Bool { work != .none }
    var isOnDevice: Bool { backend.mode == .onDevice }

    // MARK: Saving

    private func scheduleSave() {
        saveState = .pending
        saveTask?.cancel()
        saveTask = Task { [weak self] in
            try? await Task.sleep(for: .milliseconds(700))
            guard !Task.isCancelled else { return }
            await self?.saveNow()
        }
    }

    func flush() async {
        saveTask?.cancel()
        saveTask = nil
        if visit != lastSaved { await saveNow() }
    }

    private func saveNow() async {
        let snapshot = visit
        saveState = .saving
        do {
            let saved = try await backend.save(snapshot)
            lastSaved = snapshot
            // Keep what the user typed meanwhile; take the server's timestamps.
            if visit == snapshot {
                lastSaved = saved
                visit = saved
            }
            saveState = visit == lastSaved ? .saved : .pending
            app?.updateSummary(saved)
        } catch {
            saveState = .failed
            app?.handle(error)
        }
    }

    /// Replace the visit with one the backend returned, without triggering another save.
    private func apply(_ updated: Visit) {
        lastSaved = updated
        visit = updated
        saveState = .saved
        app?.updateSummary(updated)
    }

    // MARK: Recording and transcription

    func toggleRecording() async {
        switch recorder.state {
        case .idle:
            do {
                try await recorder.start()
            } catch {
                app?.handle(error)
            }
        case .recording, .paused:
            await stopAndTranscribe()
        }
    }

    func stopAndTranscribe() async {
        guard let url = recorder.stop() else { return }
        await transcribe(fileAt: url, deleteAfter: true)
    }

    func transcribe(fileAt url: URL, deleteAfter: Bool) async {
        defer { if deleteAfter { try? FileManager.default.removeItem(at: url) } }
        await flush()
        work = .transcribing
        defer { work = .none }
        do {
            apply(try await backend.transcribe(audio: url, into: visit))
        } catch {
            app?.handle(error)
        }
    }

    /// Copies an imported audio file into the app's temporary recordings folder and transcribes it.
    func importAudio(from url: URL) async {
        let scoped = url.startAccessingSecurityScopedResource()
        defer { if scoped { url.stopAccessingSecurityScopedResource() } }
        do {
            try FileManager.default.createDirectory(at: Recorder.recordingsDir, withIntermediateDirectories: true)
            let copy = Recorder.recordingsDir.appendingPathComponent("import-\(UUID().uuidString).\(url.pathExtension)")
            try FileManager.default.copyItem(at: url, to: copy)
            await transcribe(fileAt: copy, deleteAfter: true)
        } catch {
            app?.handle(error)
        }
    }

    // MARK: Note

    func generate() async {
        await flush()
        UserDefaults.standard.set(visit.template, forKey: Pref.lastTemplate)
        work = .writing
        defer { work = .none }
        do {
            apply(try await backend.generate(visit: visit, template: visit.template, instructions: instructions))
        } catch {
            app?.handle(error)
        }
    }
}
