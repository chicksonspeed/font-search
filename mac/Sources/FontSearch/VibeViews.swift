import SwiftUI

// MARK: Mode bar

/// Auto | Literal | Vibe, right above the results, plus a hint when Return would interpret.
struct SearchModeBar: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        @Bindable var model = model
        HStack(spacing: 10) {
            Picker("Search mode", selection: $model.mode) {
                ForEach(SearchMode.allCases) { m in Text(m.label).tag(m).help(m.help) }
            }
            .pickerStyle(.segmented)
            .labelsHidden()
            .fixedSize()
            .help(model.mode.help)
            .onChange(of: model.mode) { _, new in
                if new == .literal, model.vibe != nil { model.leaveVibe(keepMode: true) }
            }
            hint
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 12)
    }

    @ViewBuilder private var hint: some View {
        if model.vibe != nil || model.vibeBusy != nil || model.query.isEmpty || model.image != nil {
            EmptyView()
        } else if model.mode == .vibe {
            Text("Press Return to interpret with Claude").foregroundStyle(Theme.muted)
        } else if model.mode == .auto, model.intentHint?.mode == "vibe", model.vibeAvailable {
            Label("Sounds like a whole world. Press Return for Vibe Search", systemImage: "sparkle")
                .foregroundStyle(Theme.muted)
        }
    }
}

// MARK: Interpretation panel

struct VibePanel: View {
    @Environment(AppModel.self) private var model
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @AppStorage("vibePanelOpen") private var open = true
    @State private var editingBrief = false
    @State private var brief = ""
    @State private var refineText = ""
    @State private var onlySelected = true
    @State private var adding = false
    @State private var newAttribute = ""
    @State private var allChips = false

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            header
            if let problem = model.vibeProblem { ProblemLine(problem: problem) }
            if open, let v = model.vibe, v.isSession, let i = v.interpretation {
                VStack(alignment: .leading, spacing: 12) {
                    if !i.summary.isEmpty {
                        Text(i.summary).font(.system(size: 15, weight: .medium)).fixedSize(horizontal: false, vertical: true)
                    }
                    briefView(i)
                    chips
                    constraints(v)
                    refineRow
                    if let w = v.warnings, !w.isEmpty {
                        Text(w.joined(separator: " ")).font(.system(size: 11)).foregroundStyle(Theme.muted)
                    }
                }
                .transition(reduceMotion ? .opacity : .opacity.combined(with: .offset(y: -4)))
            }
        }
        .padding(16)
        .background(RoundedRectangle(cornerRadius: 14, style: .continuous).fill(Theme.side))
        .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous).strokeBorder(Theme.line))
        .padding(.horizontal, 12)
        .animation(reduceMotion ? nil : .easeOut(duration: 0.2), value: open)
    }

    /// One row when it fits; on narrow windows the buttons move under the title.
    private var header: some View {
        ViewThatFits(in: .horizontal) {
            HStack(spacing: 8) { title; Spacer(minLength: 8); actions }
            VStack(alignment: .leading, spacing: 8) { title; WrapLayout(spacing: 10) { actions } }
        }
        .buttonStyle(.borderless)
        .font(.system(size: 12))
    }

    private var title: some View {
        HStack(spacing: 8) {
            Button { open.toggle() } label: {
                HStack(spacing: 6) {
                    Image(systemName: "sparkle")
                    Text("How I interpreted your search").font(.system(size: 13, weight: .semibold))
                    Image(systemName: "chevron.down")
                        .font(.system(size: 9, weight: .bold))
                        .rotationEffect(.degrees(open ? 0 : -90))
                        .foregroundStyle(Theme.muted)
                }
            }
            .buttonStyle(.plain)
            .accessibilityLabel(open ? "Hide the interpretation" : "Show the interpretation")
        }
        .lineLimit(1)
        .fixedSize()
    }

    @ViewBuilder private var actions: some View {
        if let busy = model.vibeBusy {
            HStack(spacing: 6) {
                ProgressView().controlSize(.mini)
                Text(busy).foregroundStyle(Theme.muted)
            }
            .fixedSize()
        } else if model.vibe?.cached == true, model.vibe?.edited != true {
            Text("saved").font(Theme.mono).foregroundStyle(Theme.muted)
                .help("This search was interpreted before, so Claude wasn't asked again. Regenerate asks again.")
                .fixedSize()
        }
        if model.vibe?.isSession == true {
            Button { model.vibeStep("undo") } label: { Image(systemName: "arrow.uturn.backward") }
                .disabled(model.vibe?.canUndo != true).help("Undo")
                .keyboardShortcut("z", modifiers: [.command, .option])
            Button { model.vibeStep("redo") } label: { Image(systemName: "arrow.uturn.forward") }
                .disabled(model.vibe?.canRedo != true).help("Redo")
                .keyboardShortcut("z", modifiers: [.command, .option, .shift])
            Button("Original") { model.vibeStep("reset") }
                .disabled(model.vibe?.edited != true)
                .help("Go back to the first interpretation of this search")
                .fixedSize()
            Button { model.regenerate() } label: { Label("Regenerate", systemImage: "arrow.clockwise") }
                .disabled(model.vibeBusy != nil)
                .help("Ask Claude for three new directions")
                .fixedSize()
        }
        Button("Search literally") { model.leaveVibe() }
            .help("Match the words against tags only, without Claude")
            .fixedSize()
    }

    @ViewBuilder private func briefView(_ i: VibeInterpretation) -> some View {
        if editingBrief {
            VStack(alignment: .leading, spacing: 6) {
                TextEditor(text: $brief)
                    .font(.system(size: 13))
                    .frame(minHeight: 70, maxHeight: 140)
                    .scrollContentBackground(.hidden)
                    .padding(6)
                    .background(RoundedRectangle(cornerRadius: 8).fill(Theme.field))
                HStack {
                    Text("Claude rebuilds the directions from your brief.").font(.system(size: 11)).foregroundStyle(Theme.muted)
                    Spacer()
                    Button("Cancel") { editingBrief = false }
                    Button("Apply") { model.applyBrief(brief); editingBrief = false }
                        .keyboardShortcut(.defaultAction)
                        .disabled(brief.trimmingCharacters(in: .whitespaces).isEmpty || brief == i.vibePrompt)
                }
                .font(.system(size: 12))
            }
        } else {
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                Text(i.vibePrompt)
                    .font(.system(size: 13))
                    .foregroundStyle(Theme.muted)
                    .lineSpacing(2)
                    .fixedSize(horizontal: false, vertical: true)
                    .textSelection(.enabled)
                Button("Edit") { brief = i.vibePrompt; editingBrief = true }
                    .buttonStyle(.link).font(.system(size: 12))
                    .help("Edit the creative brief")
            }
        }
    }

    /// On All matches the three directions' tags add up; show the strongest unless asked for all.
    private var visibleChips: (shown: [VibeAttribute], hidden: Int) {
        let all = model.chipAttributes
        guard model.vibeDirection == nil, !allChips else { return (all, 0) }
        let wants = all.filter { !$0.avoid }.prefix(10)
        let avoids = all.filter { $0.avoid }.prefix(3)
        let shown = Array(wants) + Array(avoids)
        return (shown, all.count - shown.count)
    }

    private var chips: some View {
        WrapLayout(spacing: 6) {
            ForEach(visibleChips.shown) { a in AttributeChip(attribute: a) }
            if visibleChips.hidden > 0 {
                Button("\(visibleChips.hidden) more") { allChips = true }
                    .buttonStyle(.link).font(.system(size: 12))
                    .help("Show every tag from all three directions")
            } else if allChips, model.vibeDirection == nil {
                Button("Fewer") { allChips = false }.buttonStyle(.link).font(.system(size: 12))
            }
            if adding {
                TextField("tag", text: $newAttribute)
                    .textFieldStyle(.roundedBorder)
                    .frame(width: 130)
                    .onSubmit { model.addAttribute(newAttribute); newAttribute = ""; adding = false }
                    .onExitCommand { adding = false }
            } else {
                Button { adding = true } label: {
                    Label("Add", systemImage: "plus").font(.system(size: 12))
                        .padding(.horizontal, 9).padding(.vertical, 4)
                        .overlay(Capsule().strokeBorder(Theme.line))
                }
                .buttonStyle(.plain)
                .help(model.vibeDirection == nil ? "Add a tag to every direction" : "Add a tag to this direction")
            }
        }
    }

    @ViewBuilder private func constraints(_ v: VibeResponse) -> some View {
        if let c = v.constraints, !c.applied.isEmpty || !c.unsupported.isEmpty {
            VStack(alignment: .leading, spacing: 2) {
                if !c.applied.isEmpty {
                    Text("Requirements: " + c.applied.joined(separator: " · "))
                }
                if !c.unsupported.isEmpty {
                    Text("Can't check from the font files: " + c.unsupported.joined(separator: " · "))
                        .foregroundStyle(Theme.muted)
                }
            }
            .font(.system(size: 12))
        }
    }

    private var refineRow: some View {
        HStack(spacing: 8) {
            TextField("Refine: “make it more expensive”, “less 1970s”, “same vibe for body text”", text: $refineText)
                .textFieldStyle(.roundedBorder)
                .onSubmit(refine)
                .disabled(model.vibeBusy != nil)
            if model.vibeDirection != nil {
                Toggle("Only this direction", isOn: $onlySelected).toggleStyle(.checkbox).font(.system(size: 12))
            }
            Button("Refine", action: refine)
                .disabled(refineText.trimmingCharacters(in: .whitespaces).isEmpty || model.vibeBusy != nil)
        }
    }

    private func refine() {
        model.refine(refineText, onlySelected: onlySelected && model.vibeDirection != nil)
        refineText = ""
    }
}

/// While Claude is first interpreting, or when it couldn't.
struct VibePending: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        HStack(spacing: 8) {
            Image(systemName: "sparkle")
            if let busy = model.vibeBusy {
                Text(busy).font(.system(size: 13, weight: .medium))
                ProgressView().controlSize(.mini)
                Spacer()
                Button("Cancel") { model.leaveVibe(keepMode: true) }.buttonStyle(.borderless)
            }
        }
        .padding(14)
        .background(RoundedRectangle(cornerRadius: 14, style: .continuous).fill(Theme.side))
        .padding(.horizontal, 12)
    }
}

/// A plain sentence about why Vibe Search isn't showing, with a way out where there is one.
struct ProblemLine: View {
    let problem: VibeErrorInfo
    @Environment(AppModel.self) private var model

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 8) {
            Image(systemName: "exclamationmark.circle")
            VStack(alignment: .leading, spacing: 2) {
                Text(problem.message).fixedSize(horizontal: false, vertical: true)
                if model.vibe == nil, problem.code != "consent_declined" {
                    Text("Showing ordinary results from your Mac instead.").foregroundStyle(Theme.muted)
                }
            }
            Spacer(minLength: 0)
            if ["offline", "timeout", "rate_limited", "failed", "bad_response"].contains(problem.code) {
                Button("Try Again") { model.runVibe(model.query) }.buttonStyle(.borderless)
            }
            if ["no_key", "bad_key", "disabled"].contains(problem.code) {
                SettingsLink { Text("Settings…") }.buttonStyle(.borderless)
            }
        }
        .font(.system(size: 12))
    }
}

// MARK: Attribute chip

struct AttributeChip: View {
    let attribute: VibeAttribute
    @Environment(AppModel.self) private var model

    var body: some View {
        Menu {
            Section("Importance") {
                ForEach([("Essential", 1.0), ("Strong", 0.75), ("Some", 0.5), ("A little", 0.25)], id: \.0) { label, w in
                    Button {
                        model.setWeight(attribute, w)
                    } label: {
                        if attribute.importance == label { Label(label, systemImage: "checkmark") } else { Text(label) }
                    }
                }
            }
            Divider()
            Button(attribute.avoid ? "Want This" : "Don't Want This") { model.toggleAvoid(attribute) }
            Button(attribute.locked ? "Unlock" : "Lock (keep when refining)") { model.toggleLock(attribute) }
            Button("Search Only for “\(display)”") { model.query = attribute.value }
            Divider()
            Button("Remove", role: .destructive) { model.removeAttribute(attribute) }
        } label: {
            HStack(spacing: 5) {
                if attribute.locked { Image(systemName: "lock.fill").font(.system(size: 8)) }
                Text(attribute.avoid ? "not \(display)" : display)
                    .strikethrough(attribute.avoid, color: Theme.muted)
                WeightDots(weight: attribute.weight)
            }
            .font(.system(size: 12))
            .foregroundStyle(attribute.avoid ? Theme.muted : Theme.text)
            .padding(.horizontal, 9)
            .padding(.vertical, 4)
            .background(Capsule().fill(attribute.avoid ? Color.clear : Theme.field))
            .overlay(Capsule().strokeBorder(attribute.avoid ? Theme.line : Color.clear))
        }
        .menuStyle(.button)
        .buttonStyle(.plain)
        .menuIndicator(.hidden)
        .fixedSize()
        .help("\(attribute.importance)\(attribute.avoid ? ", unwanted" : "")\(attribute.locked ? ", locked" : ""). Click to change.")
        .accessibilityLabel("\(attribute.avoid ? "Not " : "")\(display), \(attribute.importance)")
    }

    private var display: String {
        switch attribute.value {
        case "italic-like": "slanted"
        default: attribute.value.replacingOccurrences(of: "-", with: " ")
        }
    }
}

/// Importance as up to four dots: quieter than a number, and the same in light and dark.
private struct WeightDots: View {
    let weight: Double
    var body: some View {
        let n = max(1, min(4, Int((weight * 4).rounded(.up))))
        HStack(spacing: 2) {
            ForEach(0..<4, id: \.self) { i in
                Circle().fill(i < n ? Theme.muted : Theme.line).frame(width: 3.5, height: 3.5)
            }
        }
        .accessibilityHidden(true)
    }
}

// MARK: Direction tabs

struct DirectionTabs: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            ScrollViewReader { proxy in
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 4) {
                    tab(nil, "All matches", count: model.vibe?.results?.count ?? 0).id("all")
                    ForEach(model.vibe?.directions ?? []) { d in
                        tab(d.id, d.title, count: d.results?.count ?? 0)
                            .id(d.id)
                            .contextMenu {
                                Menu("Combine With") {
                                    ForEach((model.vibe?.directions ?? []).filter { $0.id != d.id }) { other in
                                        Button(other.title) { model.combine(d, with: other) }
                                    }
                                }
                                Button("Save as Keyword “\(d.title.lowercased())”") { model.saveDirectionAsKeyword(d) }
                            }
                    }
                }
            }
            .onChange(of: model.vibeDirection) { _, id in withAnimation(.easeOut(duration: 0.2)) { proxy.scrollTo(id ?? "all") } }
            .onAppear { proxy.scrollTo(model.vibeDirection ?? "all") }
            }
            if let d = model.currentDirection {
                VStack(alignment: .leading, spacing: 2) {
                    Text(d.description).font(.system(size: 13))
                    if !d.visualReference.isEmpty {
                        Text("Think: \(d.visualReference)").font(.system(size: 12)).foregroundStyle(Theme.muted)
                    }
                }
                .fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(.horizontal, 12)
    }

    private func tab(_ id: String?, _ title: String, count: Int) -> some View {
        let on = model.vibeDirection == id
        return Button {
            model.vibeDirection = id
            if let first = model.shownResults.first, !model.shownResults.contains(where: { $0.id == model.selection }) {
                model.selection = first.id
            }
        } label: {
            HStack(spacing: 5) {
                Text(title).font(.system(size: 13, weight: on ? .semibold : .regular))
                Text("\(count)").font(Theme.mono).foregroundStyle(Theme.muted)
            }
            .padding(.horizontal, 12)
            .padding(.vertical, 6)
            .background(Capsule().fill(on ? Theme.raise : Color.clear))
            .contentShape(Capsule())
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(on ? .isSelected : [])
    }
}

// MARK: Consent

extension View {
    /// Shown once, before the first search text would be sent to Anthropic.
    func vibeConsent(_ model: AppModel) -> some View {
        alert("Use Vibe Search?", isPresented: Binding(get: { model.showConsent }, set: { model.showConsent = $0 })) {
            Button("Use Vibe Search") { model.acceptVibeConsent() }
            Button("Not Now", role: .cancel) { model.declineVibeConsent() }
        } message: {
            Text(model.vibeSettings?.notice ?? "Vibe Search uses Claude to interpret your description. Your search text is sent to Anthropic. Your font library and font files stay on your Mac.")
        }
    }
}
