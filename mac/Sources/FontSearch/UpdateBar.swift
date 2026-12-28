import SwiftUI

/// The bar across the top of the window when a new version is out. Dark ink on any theme, so it's
/// noticed, with one clear question: install now, or later.
struct UpdateBar: View {
    @State private var showNotes = false
    private var updater: Updater { Updater.shared }

    var body: some View {
        HStack(spacing: 12) {
            Image(systemName: icon).font(.system(size: 14, weight: .semibold))
            content
            Spacer(minLength: 8)
            buttons
        }
        .font(.system(size: 13))
        .foregroundStyle(Theme.inkOn)
        .padding(.horizontal, 16)
        .padding(.vertical, 9)
        .frame(maxWidth: .infinity)
        .background(Theme.ink, ignoresSafeAreaEdges: [])   // stay out of the title bar
        .accessibilityElement(children: .contain)
        .accessibilityLabel("Update")
    }

    private var icon: String {
        switch updater.state {
        case .failed: "exclamationmark.triangle"
        case .downloading, .installing: "arrow.down.circle"
        default: "sparkles"
        }
    }

    @ViewBuilder private var content: some View {
        switch updater.state {
        case .available(let r):
            Text("New update available: Font Search \(r.version). Install now?").fontWeight(.medium)
            if !r.notes.isEmpty {
                Button("What's new") { showNotes = true }
                    .buttonStyle(.plain).underline().opacity(0.8)
                    .popover(isPresented: $showNotes, arrowEdge: .bottom) { ReleaseNotes(release: r) }
            }
        case .downloading(let r, let f):
            Text("Downloading Font Search \(r.version)…")
            ProgressView(value: f).progressViewStyle(.linear).tint(Theme.inkOn).frame(width: 140)
            Text("\(Int(f * 100))%").font(Theme.mono).opacity(0.8)
        case .installing(let r):
            Text("Installing Font Search \(r.version). The app restarts in a moment.")
            ProgressView().controlSize(.small).tint(Theme.inkOn)
        case .failed(let message, _):
            Text(message).lineLimit(2)
        default:
            EmptyView()
        }
    }

    @ViewBuilder private var buttons: some View {
        switch updater.state {
        case .available:
            Button("Later") { updater.later() }
                .buttonStyle(BarButton(primary: false))
                .keyboardShortcut(.cancelAction)
            Button("Yes, Install") { updater.install() }
                .buttonStyle(BarButton(primary: true))
        case .downloading:
            Button("Cancel") { updater.cancel() }.buttonStyle(BarButton(primary: false))
        case .failed:
            Button("Open Download Page") { updater.openPage() }.buttonStyle(BarButton(primary: false))
            Button("Later") { updater.dismissFailure() }.buttonStyle(BarButton(primary: false))
        default:
            EmptyView()
        }
    }
}

private struct BarButton: ButtonStyle {
    let primary: Bool
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 12, weight: .semibold))
            .padding(.horizontal, 12)
            .padding(.vertical, 5)
            .foregroundStyle(primary ? Theme.ink : Theme.inkOn)
            .background(Capsule().fill(primary ? Theme.inkOn : Theme.inkOn.opacity(0.14)))
            .scaleEffect(configuration.isPressed ? 0.97 : 1)
            .animation(.easeOut(duration: 0.12), value: configuration.isPressed)
            .fixedSize()
    }
}

private struct ReleaseNotes: View {
    let release: Updater.Release
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 8) {
                Text("Font Search \(release.version)").font(.system(size: 15, weight: .semibold))
                Text(notes).font(.system(size: 13)).textSelection(.enabled)
            }
            .padding(16)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .frame(width: 420, height: 360)
    }

    private var notes: AttributedString {
        (try? AttributedString(markdown: release.notes,
                               options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace)))
            ?? AttributedString(release.notes)
    }
}

/// The Updates section in Settings.
struct UpdateSettings: View {
    @Bindable private var updater = Updater.shared

    var body: some View {
        Section("Updates") {
            Toggle("Check for updates automatically", isOn: $updater.autoCheck)
            HStack {
                Button("Check Now") { Task { await updater.check(manual: true) } }
                    .disabled(updater.busy)
                Text(status).foregroundStyle(Theme.muted)
            }
        }
    }

    private var status: String {
        let v = "Version \(Updater.currentVersion)"
        switch updater.state {
        case .checking: return "\(v) · checking…"
        case .upToDate: return "\(v) · up to date"
        case .available(let r): return "\(v) · \(r.version) is available"
        case .downloading(let r, _), .installing(let r): return "\(v) · installing \(r.version)"
        case .failed(let m, _): return m
        case .idle:
            if let d = updater.lastChecked {
                return "\(v) · checked \(d.formatted(.relative(presentation: .named)))"
            }
            return v
        }
    }
}
