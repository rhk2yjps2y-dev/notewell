import SwiftUI

struct MainView: View {
    @Environment(AppModel.self) private var app
    @State private var search = ""
    @State private var showSettings = false
    @State private var pendingDelete: VisitSummary?

    private struct DayGroup: Identifiable {
        let id: Date
        let visits: [VisitSummary]
    }

    private var groups: [DayGroup] {
        let filtered = search.isBlank ? app.visits : app.visits.filter {
            $0.title.localizedCaseInsensitiveContains(search)
        }
        let calendar = Calendar.current
        return Dictionary(grouping: filtered) { calendar.startOfDay(for: $0.createdAt) }
            .map { DayGroup(id: $0.key, visits: $0.value.sorted { $0.createdAt > $1.createdAt }) }
            .sorted { $0.id > $1.id }
    }

    var body: some View {
        @Bindable var app = app
        NavigationSplitView {
            List(selection: $app.selection) {
                ForEach(groups) { group in
                    Section(dayTitle(group.id)) {
                        ForEach(group.visits) { visit in
                            NavigationLink(value: visit.id) {
                                VisitRow(visit: visit, templateName: templateName(visit.template))
                            }
                            .swipeActions {
                                Button("Delete", systemImage: "trash", role: .destructive) { pendingDelete = visit }
                            }
                            .contextMenu {
                                Button("Delete", systemImage: "trash", role: .destructive) { pendingDelete = visit }
                            }
                        }
                    }
                }
            }
            .overlay {
                if app.visits.isEmpty && !app.isLoading {
                    ContentUnavailableView {
                        Label("No visits yet", systemImage: "waveform")
                    } description: {
                        Text("Tap + to start a visit and record it with the patient's consent.")
                    } actions: {
                        Button("New visit") { Task { await app.newVisit() } }
                            .buttonStyle(.borderedProminent)
                    }
                } else if !search.isBlank && groups.isEmpty {
                    ContentUnavailableView.search(text: search)
                }
            }
            .searchable(text: $search, prompt: "Search visits")
            .refreshable { await app.refresh() }
            .navigationTitle("Visits")
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button { showSettings = true } label: { Image(systemName: "gearshape") }
                        .accessibilityLabel("Settings")
                }
                ToolbarItem(placement: .primaryAction) {
                    Button { Task { await app.newVisit() } } label: { Image(systemName: "plus") }
                        .accessibilityLabel("New visit")
                        .keyboardShortcut("n", modifiers: .command)
                }
            }
            .navigationSplitViewColumnWidth(min: 280, ideal: 320)
        } detail: {
            if let id = app.selection {
                VisitDetailView(visitID: id).id(id)
            } else {
                ContentUnavailableView {
                    Label("Select a visit", systemImage: "doc.text")
                } description: {
                    Text("Or start a new one with +.")
                }
            }
        }
        .task { await app.refresh() }
        .sheet(isPresented: $showSettings) { SettingsView() }
        .confirmationDialog(
            "Delete this visit?", isPresented: Binding(get: { pendingDelete != nil }, set: { if !$0 { pendingDelete = nil } }),
            titleVisibility: .visible, presenting: pendingDelete
        ) { visit in
            Button("Delete \(visit.title)", role: .destructive) { Task { await app.delete(visit.id) } }
        } message: { _ in
            Text("The transcript and note are deleted permanently.")
        }
    }

    private func templateName(_ id: String) -> String {
        app.templates.first { $0.id == id }?.name ?? id
    }

    private func dayTitle(_ day: Date) -> String {
        let calendar = Calendar.current
        if calendar.isDateInToday(day) { return "Today" }
        if calendar.isDateInYesterday(day) { return "Yesterday" }
        return day.formatted(.dateTime.weekday(.wide).month(.abbreviated).day())
    }
}

private struct VisitRow: View {
    let visit: VisitSummary
    let templateName: String

    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(visit.title).font(.body.weight(.medium)).lineLimit(1)
            HStack(spacing: 6) {
                Text(visit.createdAt.formatted(date: .omitted, time: .shortened))
                Text("·")
                Text(templateName)
                if visit.hasNote {
                    Spacer()
                    Image(systemName: "checkmark.circle.fill").foregroundStyle(.tint)
                        .accessibilityLabel("Has note")
                }
            }
            .font(.caption)
            .foregroundStyle(.secondary)
        }
        .padding(.vertical, 2)
    }
}
