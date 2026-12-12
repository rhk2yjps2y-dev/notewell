import SwiftUI

struct ServerSignInView: View {
    @Environment(AppModel.self) private var app

    @State private var address = ""
    @State private var username = ""
    @State private var password = ""
    @State private var totp = ""
    @State private var needsCode = false
    @State private var working = false
    @State private var message: String?
    @FocusState private var focus: Field?

    private enum Field { case address, username, password, totp }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    HStack(spacing: 14) {
                        LogoMark(size: 44)
                        VStack(alignment: .leading, spacing: 2) {
                            Text("Sign in").font(.title2.weight(.semibold))
                            Text("Use the account from your QuillBird server.")
                                .font(.subheadline).foregroundStyle(.secondary)
                        }
                    }
                    .listRowBackground(Color.clear)
                }

                Section("Server") {
                    TextField("clinic.example.org", text: $address)
                        .textContentType(.URL)
                        .keyboardType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .focused($focus, equals: .address)
                        .submitLabel(.next)
                        .onSubmit { focus = .username }
                }

                Section("Account") {
                    TextField("Username", text: $username)
                        .textContentType(.username)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .focused($focus, equals: .username)
                        .submitLabel(.next)
                        .onSubmit { focus = .password }
                    SecureField("Password", text: $password)
                        .textContentType(.password)
                        .focused($focus, equals: .password)
                        .submitLabel(needsCode ? .next : .go)
                        .onSubmit {
                            if needsCode { focus = .totp } else { submit() }
                        }
                    if needsCode {
                        TextField("6-digit code from your authenticator", text: $totp)
                            .textContentType(.oneTimeCode)
                            .keyboardType(.numberPad)
                            .focused($focus, equals: .totp)
                    }
                }

                if let message {
                    Section {
                        Label(message, systemImage: "exclamationmark.triangle")
                            .foregroundStyle(.red)
                            .font(.subheadline)
                    }
                }

                Section {
                    Button(action: submit) {
                        HStack {
                            Spacer()
                            if working { ProgressView() } else { Text("Sign in").fontWeight(.semibold) }
                            Spacer()
                        }
                    }
                    .disabled(working || address.isBlank || username.isBlank || password.isEmpty)
                } footer: {
                    Text("You'll sign in again each time QuillBird is reopened. Your password isn't stored on this device.")
                }
            }
            .navigationTitle("")
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Back") { Task { await app.leaveMode(eraseLocal: false) } }
                }
            }
            .onAppear {
                if address.isEmpty { address = app.serverAddress }
                if username.isEmpty { username = app.username }
                focus = address.isEmpty ? .address : (username.isEmpty ? .username : .password)
            }
        }
    }

    private func submit() {
        guard !working else { return }
        working = true
        message = nil
        Task {
            defer { working = false }
            do {
                try await app.signIn(address: address, username: username, password: password,
                                     totp: totp.filter(\.isNumber))
                password = ""
                totp = ""
            } catch BackendError.totpRequired(let text) {
                if needsCode { message = text }
                needsCode = true
                focus = .totp
            } catch {
                message = error.localizedDescription
            }
        }
    }
}
