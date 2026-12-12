import SwiftUI

struct SettingsView: View {
    @Environment(AppModel.self) private var app
    @Environment(\.dismiss) private var dismiss

    @AppStorage(Pref.accentHex) private var accentHex = Brand.defaultHex
    @AppStorage(Pref.theme) private var theme = "system"
    @AppStorage(Pref.requireUnlock) private var requireUnlock = true
    @AppStorage(Pref.retentionDays) private var retentionDays = 30

    @State private var confirmErase = false
    @State private var confirmSwitch = false

    private var accent: Binding<Color> {
        Binding(get: { Color(hex: accentHex) ?? .blue }, set: { accentHex = $0.hexString })
    }

    var body: some View {
        NavigationStack {
            Form {
                accountSection

                Section {
                    Toggle("Lock with \(AppLock.biometryName)", isOn: $requireUnlock)
                } header: {
                    Text("Security")
                } footer: {
                    Text("QuillBird locks when you leave the app and hides its contents in the app switcher.")
                }

                Section("Appearance") {
                    ColorPicker("Accent color", selection: accent, supportsOpacity: false)
                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: 12) {
                            ForEach(Brand.presets, id: \.hex) { preset in
                                Button {
                                    accentHex = preset.hex
                                } label: {
                                    Circle()
                                        .fill(Color(hex: preset.hex) ?? .blue)
                                        .frame(width: 30, height: 30)
                                        .overlay {
                                            if accentHex.uppercased() == preset.hex {
                                                Image(systemName: "checkmark").font(.caption.bold()).foregroundStyle(.white)
                                            }
                                        }
                                }
                                .buttonStyle(.plain)
                                .accessibilityLabel(preset.name)
                            }
                        }
                        .padding(.vertical, 4)
                    }
                    if accentHex.uppercased() != Brand.defaultHex {
                        Button("Reset to QuillBird blue") { accentHex = Brand.defaultHex }
                    }
                    Picker("Theme", selection: $theme) {
                        Text("System").tag("system")
                        Text("Light").tag("light")
                        Text("Dark").tag("dark")
                    }
                    .pickerStyle(.segmented)
                }

                if app.mode == .onDevice {
                    Section {
                        Picker("Keep visits for", selection: $retentionDays) {
                            Text("7 days").tag(7)
                            Text("30 days").tag(30)
                            Text("90 days").tag(90)
                            Text("Until I delete them").tag(0)
                        }
                        Button("Delete all visits on this device", role: .destructive) { confirmErase = true }
                    } header: {
                        Text("Data on this device")
                    } footer: {
                        Text("Visits are encrypted by iOS, unreadable while the device is locked, and never included in iCloud or computer backups. Older visits are deleted automatically.")
                    }
                }

                Section {
                    Button(app.mode == .server ? "Switch to on-device mode…" : "Switch to a QuillBird server…") {
                        confirmSwitch = true
                    }
                }

                Section("About") {
                    LabeledContent("Version", value: Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "–")
                    Link("Website", destination: Brand.website)
                    Link("Source code", destination: Brand.source)
                    Text("QuillBird drafts notes for a licensed clinician to review. It is not a medical device and does not provide medical advice.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }
            .navigationTitle("Settings")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } }
            }
            .confirmationDialog("Delete all visits on this device?", isPresented: $confirmErase, titleVisibility: .visible) {
                Button("Delete all", role: .destructive) { app.eraseAllLocalVisits() }
            } message: {
                Text("This can't be undone.")
            }
            .confirmationDialog("Switch mode?", isPresented: $confirmSwitch, titleVisibility: .visible) {
                if app.mode == .onDevice {
                    Button("Switch and keep visits on this device") { switchMode(erase: false) }
                    Button("Switch and delete visits on this device", role: .destructive) { switchMode(erase: true) }
                } else {
                    Button("Sign out and switch") { switchMode(erase: false) }
                }
            } message: {
                Text("You'll go back to the welcome screen to choose.")
            }
        }
    }

    @ViewBuilder private var accountSection: some View {
        Section("Account") {
            if app.mode == .server {
                LabeledContent("Server", value: app.serverHost)
                if let user = app.serverUser {
                    LabeledContent("Signed in as", value: user.username)
                    LabeledContent("Role", value: user.role.capitalized)
                    LabeledContent("Two-step verification", value: user.totpEnabled ? "On" : "Off")
                }
                Button("Sign out", role: .destructive) {
                    dismiss()
                    Task { await app.signOut() }
                }
            } else {
                LabeledContent("Mode", value: "On this device")
                LabeledContent("Speech recognition", value: OnDeviceTranscriber.isAvailable ? "On-device" : "Unavailable")
                LabeledContent("Note writing", value: OnDeviceNoteWriter.unavailableReason == nil ? "Apple Intelligence" : "Unavailable")
            }
        }
    }

    private func switchMode(erase: Bool) {
        dismiss()
        Task { await app.leaveMode(eraseLocal: erase) }
    }
}
