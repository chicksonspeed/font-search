import SwiftUI

struct SidebarView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        @Bindable var model = model
        List(selection: Binding(get: { model.source }, set: { model.source = $0 ?? .all })) {
            Section {
                row(.all, "textformat", count: model.library?.total)
                row(.favorites, "star", count: model.library?.favorites)
                row(.recent, "clock", count: nil)
            }
            if let kinds = model.library?.kinds, !kinds.isEmpty {
                Section("Kinds") {
                    ForEach(kinds, id: \.name) { k in
                        row(.kind(k.name), nil, count: k.count)
                    }
                }
            }
        }
        .listStyle(.sidebar)
        .safeAreaInset(edge: .bottom) { StatusFooter() }
    }

    private func row(_ source: Source, _ icon: String?, count: Int?) -> some View {
        HStack {
            if let icon { Label(source.title, systemImage: icon) } else { Text(source.title) }
            Spacer()
            if let count { Text("\(count)").font(Theme.mono).foregroundStyle(Theme.muted) }
        }
        .tag(source)
    }
}

/// One quiet line at the bottom of the sidebar: progress while new fonts are described, else a summary.
private struct StatusFooter: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            if let r = model.library?.refresh, r.busy {
                Text(r.message.isEmpty ? "Looking for new fonts…" : r.message)
                if r.total > 0 {
                    ProgressView(value: Double(r.done), total: Double(r.total)).tint(Theme.ink)
                } else {
                    ProgressView().controlSize(.small)
                }
            } else if let lib = model.library {
                Text(lib.refresh.message.isEmpty ? "\(lib.total) families · up to date" : lib.refresh.message)
            }
            Button { model.showTags = true } label: { Label("Browse tags", systemImage: "tag") }
                .buttonStyle(.borderless)
                .foregroundStyle(Theme.muted)
                .help("Every searchable tag, and your own keywords")
        }
        .font(.system(size: 11))
        .foregroundStyle(Theme.muted)
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.horizontal, 16)
        .padding(.vertical, 12)
    }
}
