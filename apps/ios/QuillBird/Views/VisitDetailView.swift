import SwiftUI
import UIKit
import UniformTypeIdentifiers

struct VisitDetailView: View {
    let visitID: String
    @Environment(AppModel.self) private var app
    @State private var editor: VisitEditor?
    @State private var loadError: String?

    var body: some View {
        Group {
            if let editor {
                VisitEditorView(editor: editor)
            } else if let loadError {
                ContentUnavailableView("Couldn't open this visit", systemImage: "exclamationmark.triangle",
                                       description: Text(loadError))
            } else {
                ProgressView()
            }
        }
        .task(id: visitID) {
            guard let backend = app.backend else { return }
            do {
                let visit = try await backend.visit(id: visitID)
                editor = VisitEditor(visit: visit, backend: backend, app: app)
            } catch {
                loadError = error.localizedDescription
                app.handle(error)
            }
        }
    }
}

private struct VisitEditorView: View {
    @Bindable var editor: VisitEditor
    @Environment(AppModel.self) private var app
    @State private var importing = false
    @State private var confirmDelete = false
    @State private var copiedSection: Int?
    @FocusState private var focused: Bool

    private var sections: [NoteSection] { NoteSection.parse(editor.visit.note) }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                header
                RecordCard(editor: editor, importing: $importing)
                transcriptCard
                noteCard
                Text("Draft for clinician review. Check every detail before it goes in the chart.")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                    .frame(maxWidth: .infinity, alignment: .center)
            }
            .padding(20)
            .frame(maxWidth: 820)
            .frame(maxWidth: .infinity)
        }
        .scrollDismissesKeyboard(.interactively)
        .navigationTitle(editor.visit.label.isBlank ? "Visit" : editor.visit.label)
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .status) { SaveBadge(state: editor.saveState) }
            ToolbarItemGroup(placement: .primaryAction) {
                if !editor.visit.note.isBlank {
                    ShareLink(item: editor.visit.note, subject: Text(editor.visit.label.isBlank ? "Visit note" : editor.visit.label))
                }
                Menu {
                    Button("Delete visit", systemImage: "trash", role: .destructive) { confirmDelete = true }
                } label: {
                    Image(systemName: "ellipsis.circle")
                }
            }
            ToolbarItemGroup(placement: .keyboard) {
                Spacer()
                Button("Done") { focused = false }
            }
        }
        .fileImporter(isPresented: $importing, allowedContentTypes: [.audio]) { result in
            if case .success(let url) = result {
                Task { await editor.importAudio(from: url) }
            }
        }
        .confirmationDialog("Delete this visit?", isPresented: $confirmDelete, titleVisibility: .visible) {
            Button("Delete", role: .destructive) {
                let id = editor.visit.id
                Task { await app.delete(id) }
            }
        } message: {
            Text("The transcript and note are deleted permanently.")
        }
        .onDisappear {
            let editor = editor
            Task {
                if editor.recorder.state != .idle {
                    await editor.stopAndTranscribe()
                } else {
                    await editor.flush()
                }
            }
        }
    }

    private var header: some View {
        VStack(alignment: .leading, spacing: 10) {
            TextField("Visit title (avoid full patient names)", text: $editor.visit.label)
                .font(.title2.weight(.semibold))
                .focused($focused)
                .submitLabel(.done)
            HStack(spacing: 10) {
                Text(editor.visit.createdAt.formatted(date: .abbreviated, time: .shortened))
                    .foregroundStyle(.secondary)
                Spacer()
                Picker("Note type", selection: $editor.visit.template) {
                    ForEach(app.templates) { t in Text(t.name).tag(t.id) }
                }
                .pickerStyle(.menu)
            }
            .font(.subheadline)
        }
    }

    private var transcriptCard: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Text("Transcript").font(.headline)
                Spacer()
                if editor.work == .transcribing {
                    ProgressView().controlSize(.small)
                    Text("Transcribing…").font(.caption).foregroundStyle(.secondary)
                } else if !editor.visit.transcript.isBlank {
                    Text("\(editor.visit.transcript.wordCount) words").font(.caption).foregroundStyle(.secondary)
                }
            }
            TextEditor(text: $editor.visit.transcript)
                .focused($focused)
                .frame(minHeight: 160)
                .scrollContentBackground(.hidden)
                .disabled(editor.work == .transcribing)
                .overlay(alignment: .topLeading) {
                    if editor.visit.transcript.isEmpty {
                        Text("Record the visit, import audio, or type or paste a transcript.")
                            .foregroundStyle(.tertiary)
                            .padding(.top, 8).padding(.leading, 5)
                            .allowsHitTesting(false)
                    }
                }
        }
        .card()
    }

    private var noteCard: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Note").font(.headline)
            if editor.isOnDevice, let reason = OnDeviceNoteWriter.unavailableReason {
                Label(reason, systemImage: "info.circle")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
            TextField("Extra instructions (optional), e.g. \"use metric units\"", text: $editor.instructions, axis: .vertical)
                .focused($focused)
                .lineLimit(1...3)
                .textFieldStyle(.roundedBorder)
            Button {
                focused = false
                Task { await editor.generate() }
            } label: {
                HStack {
                    if editor.work == .writing { ProgressView().tint(.white) }
                    Text(editor.work == .writing ? "Writing note…" : (editor.visit.note.isBlank ? "Write note" : "Rewrite note"))
                        .fontWeight(.semibold)
                }
                .frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent)
            .controlSize(.large)
            .disabled(editor.isBusy || editor.visit.transcript.isBlank
                      || (editor.isOnDevice && OnDeviceNoteWriter.unavailableReason != nil))

            if !sections.isEmpty {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 8) {
                        ForEach(sections) { section in
                            Button {
                                copy(section.text)
                                copiedSection = section.id
                            } label: {
                                Label(section.displayTitle,
                                      systemImage: copiedSection == section.id ? "checkmark" : "doc.on.doc")
                                    .font(.caption.weight(.medium))
                            }
                            .buttonStyle(.bordered)
                            .controlSize(.small)
                        }
                    }
                }
            }

            if !editor.visit.note.isBlank || editor.work == .writing {
                TextEditor(text: $editor.visit.note)
                    .focused($focused)
                    .font(.system(.callout, design: .monospaced))
                    .frame(minHeight: 260)
                    .scrollContentBackground(.hidden)
                    .disabled(editor.work == .writing)
                HStack {
                    Spacer()
                    Button {
                        copy(editor.visit.note)
                        copiedSection = -1
                    } label: {
                        Label(copiedSection == -1 ? "Copied" : "Copy note",
                              systemImage: copiedSection == -1 ? "checkmark" : "doc.on.doc")
                    }
                    .buttonStyle(.bordered)
                }
            }
        }
        .card()
    }

    /// Copies to this device only (not Universal Clipboard) and clears after two minutes.
    private func copy(_ text: String) {
        UIPasteboard.general.setItems(
            [[UTType.plainText.identifier: text]],
            options: [.localOnly: true, .expirationDate: Date().addingTimeInterval(120)])
        UIImpactFeedbackGenerator(style: .light).impactOccurred()
    }
}

private struct SaveBadge: View {
    let state: VisitEditor.SaveState
    var body: some View {
        switch state {
        case .saved: Label("Saved", systemImage: "checkmark").labelStyle(.titleOnly).font(.caption).foregroundStyle(.secondary)
        case .pending, .saving: Text("Saving…").font(.caption).foregroundStyle(.secondary)
        case .failed: Label("Not saved", systemImage: "exclamationmark.triangle").font(.caption).foregroundStyle(.red)
        }
    }
}

private struct RecordCard: View {
    @Bindable var editor: VisitEditor
    @Binding var importing: Bool
    @AppStorage(Pref.accentHex) private var accentHex = Brand.defaultHex

    private var recorder: Recorder { editor.recorder }
    private var isActive: Bool { recorder.state != .idle }

    var body: some View {
        VStack(spacing: 14) {
            if !isActive {
                Toggle("The patient agreed to be recorded", isOn: $editor.consent)
                    .font(.subheadline)
            }
            HStack(spacing: 16) {
                Button {
                    Task { await editor.toggleRecording() }
                } label: {
                    ZStack {
                        Circle().fill(isActive ? Color.red : (Color(hex: accentHex) ?? Color.blue))
                        Image(systemName: isActive ? "stop.fill" : "mic.fill")
                            .font(.title2)
                            .foregroundStyle(.white)
                    }
                    .frame(width: 64, height: 64)
                }
                .buttonStyle(.plain)
                .disabled((!isActive && !editor.consent) || editor.isBusy)
                .opacity((!isActive && !editor.consent) || editor.isBusy ? 0.4 : 1)
                .accessibilityLabel(isActive ? "Stop and transcribe" : "Start recording")

                VStack(alignment: .leading, spacing: 6) {
                    Text(timeString(recorder.elapsed))
                        .font(.title3.monospacedDigit().weight(.semibold))
                    Waveform(levels: recorder.levels, active: recorder.state == .recording,
                             color: Color(hex: accentHex) ?? Color.blue)
                        .frame(height: 30)
                }

                if isActive {
                    Button {
                        if recorder.state == .paused { recorder.resume() } else { recorder.pause() }
                    } label: {
                        Image(systemName: recorder.state == .paused ? "play.fill" : "pause.fill")
                            .frame(width: 22, height: 22)
                    }
                    .buttonStyle(.bordered)
                    .accessibilityLabel(recorder.state == .paused ? "Resume" : "Pause")
                }
            }
            HStack {
                Text(statusText).font(.caption).foregroundStyle(.secondary)
                Spacer()
                if !isActive {
                    Button("Import audio", systemImage: "square.and.arrow.down") { importing = true }
                        .font(.caption)
                        .disabled(editor.isBusy)
                }
            }
        }
        .card()
    }

    private var statusText: String {
        switch recorder.state {
        case .recording: return "Recording. Tap stop to transcribe."
        case .paused: return "Paused."
        case .idle:
            if editor.work == .transcribing { return "Transcribing…" }
            return editor.isOnDevice ? "Transcribed on this device." : "Audio is sent to your server, then deleted."
        }
    }

    private func timeString(_ t: TimeInterval) -> String {
        let s = Int(t)
        return s >= 3600 ? String(format: "%d:%02d:%02d", s / 3600, s / 60 % 60, s % 60)
                         : String(format: "%d:%02d", s / 60, s % 60)
    }
}

private struct Waveform: View {
    let levels: [Float]
    let active: Bool
    let color: Color

    var body: some View {
        Canvas { context, size in
            let count = levels.count
            guard count > 0 else { return }
            let step = size.width / CGFloat(count)
            let barWidth = max(2, step * 0.55)
            for (i, level) in levels.enumerated() {
                let h = max(3, CGFloat(level) * size.height)
                let rect = CGRect(x: CGFloat(i) * step, y: (size.height - h) / 2, width: barWidth, height: h)
                context.fill(Path(roundedRect: rect, cornerRadius: barWidth / 2),
                             with: .color(active ? color : Color.secondary.opacity(0.4)))
            }
        }
        .accessibilityHidden(true)
    }
}
