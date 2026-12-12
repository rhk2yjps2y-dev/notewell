import Foundation
import Observation
import SwiftUI

@Observable
@MainActor
final class AppModel {
    private(set) var mode: AppMode
    private(set) var backend: VisitBackend?
    private(set) var serverUser: ServerBackend.User?

    var serverAddress: String
    var username: String

    var visits: [VisitSummary] = []
    var templates: [NoteTemplateInfo] = NoteTemplates.all.map(\.info)
    var selection: String?
    var isLoading = false
    var errorMessage: String?

    var isLocked = false

    private let defaults = UserDefaults.standard
    private enum Key {
        static let mode = "mode", server = "serverAddress", username = "username"
    }

    init() {
        mode = AppMode(rawValue: defaults.string(forKey: Key.mode) ?? "") ?? .none
        serverAddress = defaults.string(forKey: Key.server) ?? ""
        username = defaults.string(forKey: Key.username) ?? ""
        defaults.register(defaults: [Pref.requireUnlock: true, Pref.retentionDays: 30, Pref.theme: "system"])
        Recorder.cleanUp()
        #if DEBUG
        DemoData.applyLaunchArguments()
        mode = AppMode(rawValue: defaults.string(forKey: Key.mode) ?? "") ?? .none
        #endif
        if mode == .onDevice {
            backend = OnDeviceBackend()
            isLocked = requireUnlock
        }
    }

    var requireUnlock: Bool { defaults.bool(forKey: Pref.requireUnlock) }

    /// In server mode the app needs a signed-in session before showing anything.
    var needsServerSignIn: Bool { mode == .server && backend == nil }

    var serverHost: String {
        (backend as? ServerBackend)?.baseURL.host ?? serverAddress
    }

    // MARK: Choosing a mode

    func chooseOnDevice() {
        setMode(.onDevice)
        backend = OnDeviceBackend()
        Task { await refresh() }
    }

    func chooseServer() {
        setMode(.server)
        backend = nil
    }

    private func setMode(_ mode: AppMode) {
        self.mode = mode
        defaults.set(mode.rawValue, forKey: Key.mode)
        visits = []
        selection = nil
        templates = NoteTemplates.all.map(\.info)
    }

    /// Leave the current mode and go back to the welcome screen.
    func leaveMode(eraseLocal: Bool) async {
        await signOut()
        if eraseLocal { LocalStore().eraseAll() }
        backend = nil
        setMode(.none)
    }

    // MARK: Server sign-in

    func signIn(address: String, username: String, password: String, totp: String) async throws {
        let url = try ServerBackend.normalize(address)
        let server = ServerBackend(baseURL: url)
        let status = try await server.status()
        if status.setupRequired {
            throw BackendError.finishSetupOnWeb(
                "This server hasn't been set up yet. Open \(url.host ?? "it") in a browser to create the first account.")
        }
        let user = try await server.login(username: username, password: password, totp: totp)
        serverAddress = url.absoluteString
        self.username = username
        defaults.set(serverAddress, forKey: Key.server)
        defaults.set(username, forKey: Key.username)
        serverUser = user
        backend = server
        isLocked = false
        await refresh()
    }

    func signOut() async {
        if let server = backend as? ServerBackend {
            await server.logout()
            backend = nil
        }
        serverUser = nil
        if mode == .server {
            visits = []
            selection = nil
        }
    }

    // MARK: Visits

    func refresh() async {
        guard let backend else { return }
        isLoading = true
        defer { isLoading = false }
        do {
            visits = try await backend.listVisits()
            #if DEBUG
            if DemoData.openFirst, selection == nil { selection = visits.first?.id }
            #endif
            if let t = try? await backend.templates(), !t.isEmpty { templates = t }
            if let selection, !visits.contains(where: { $0.id == selection }) { self.selection = nil }
        } catch {
            handle(error)
        }
    }

    func newVisit() async {
        guard let backend else { return }
        let template = defaults.string(forKey: Pref.lastTemplate) ?? NoteTemplates.defaultID
        do {
            let visit = try await backend.createVisit(template: template)
            visits.insert(visit.summary, at: 0)
            selection = visit.id
        } catch {
            handle(error)
        }
    }

    func delete(_ id: String) async {
        guard let backend else { return }
        do {
            try await backend.deleteVisit(id: id)
            visits.removeAll { $0.id == id }
            if selection == id { selection = nil }
        } catch {
            handle(error)
        }
    }

    func updateSummary(_ visit: Visit) {
        if let i = visits.firstIndex(where: { $0.id == visit.id }) {
            visits[i] = visit.summary
        } else {
            visits.insert(visit.summary, at: 0)
        }
    }

    func eraseAllLocalVisits() {
        LocalStore().eraseAll()
        if mode == .onDevice {
            backend = OnDeviceBackend()
            visits = []
            selection = nil
        }
    }

    func handle(_ error: Error) {
        if error is CancellationError { return }
        if case BackendError.signedOut = error {
            backend = nil
            serverUser = nil
            visits = []
            selection = nil
            errorMessage = error.localizedDescription
            return
        }
        errorMessage = error.localizedDescription
    }

    // MARK: Lock

    func sceneChanged(to phase: ScenePhase) {
        switch phase {
        case .background:
            if requireUnlock && backend != nil { isLocked = true }
        default:
            break
        }
    }

    func unlock() async {
        if await AppLock.unlock() { isLocked = false }
    }
}
