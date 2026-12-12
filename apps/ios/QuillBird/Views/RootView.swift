import SwiftUI

struct RootView: View {
    @Environment(AppModel.self) private var app
    @Environment(\.scenePhase) private var scenePhase
    @AppStorage(Pref.accentHex) private var accentHex = Brand.defaultHex
    @AppStorage(Pref.theme) private var theme = "system"

    var body: some View {
        content
            .overlay {
                if app.isLocked {
                    LockView().transition(.opacity)
                } else if scenePhase != .active && app.backend != nil {
                    // Hides patient information from the app switcher snapshot.
                    PrivacyCover()
                }
            }
            .animation(.easeOut(duration: 0.2), value: app.isLocked)
            .tint(Color(hex: accentHex) ?? .blue)
            .preferredColorScheme(theme == "light" ? .light : theme == "dark" ? .dark : nil)
            .onChange(of: scenePhase) { _, phase in app.sceneChanged(to: phase) }
            .alert("Something went wrong", isPresented: Binding(
                get: { app.errorMessage != nil },
                set: { if !$0 { app.errorMessage = nil } }
            )) {
                Button("OK", role: .cancel) {}
            } message: {
                Text(app.errorMessage ?? "")
            }
    }

    @ViewBuilder private var content: some View {
        switch app.mode {
        case .none:
            OnboardingView()
        case .server where app.needsServerSignIn:
            ServerSignInView()
        case .server, .onDevice:
            MainView()
        }
    }
}

struct PrivacyCover: View {
    var body: some View {
        ZStack {
            Color(.systemBackground).ignoresSafeArea()
            LogoMark(size: 72)
        }
    }
}

struct LockView: View {
    @Environment(AppModel.self) private var app

    var body: some View {
        ZStack {
            Color(.systemBackground).ignoresSafeArea()
            VStack(spacing: 18) {
                LogoMark(size: 72)
                Text("QuillBird is locked").font(.title3.weight(.semibold))
                Button {
                    Task { await app.unlock() }
                } label: {
                    Label("Unlock with \(AppLock.biometryName)", systemImage: "lock.open")
                        .frame(minWidth: 220)
                }
                .buttonStyle(.borderedProminent)
                .controlSize(.large)
            }
        }
        .task { await app.unlock() }
    }
}
