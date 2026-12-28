import SwiftUI

/// Every searchable tag with how many fonts carry it, plus the person's own keywords.
struct TagsView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    @State private var vocab: Vocab?
    @State private var filter = ""
    @State private var editing: KeywordDraft?

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                Text("Tags").font(.system(size: 17, weight: .semibold))
                Spacer()
                TextField("Filter tags", text: $filter).textFieldStyle(.roundedBorder).frame(width: 200)
                Button("Done") { dismiss() }.keyboardShortcut(.defaultAction)
            }
            .padding(16)
            Divider()
            ScrollView {
                if let v = vocab {
                    VStack(alignment: .leading, spacing: 22) {
                        keywords(v)
                        ForEach(v.facets) { f in
                            section(facetLabels[f.facet] ?? f.facet.capitalized, f.values)
                        }
                        section("Also in your library", v.extra,
                                note: "Words Claude added when it described your fonts.")
                        Text("Font Search also understands \(v.synonymCount) everyday words, such as “weird”, “pastel” or “vampire”, and turns them into the tags above.")
                            .font(.system(size: 12)).foregroundStyle(Theme.muted)
                    }
                    .padding(16)
                } else {
                    ProgressView().padding(40)
                }
            }
        }
        .frame(width: 640, height: 640)
        .background(Theme.bg)
        .task { await load() }
        .sheet(item: $editing) { draft in
            KeywordEditor(draft: draft, vocab: vocab) { await load() }.environment(model)
        }
        .onAppear {
            if let w = model.teachWord { editing = KeywordDraft(word: w, values: []); model.teachWord = nil }
        }
    }

    private func load() async {
        vocab = try? await model.engine.vocab()
    }

    @ViewBuilder
    private func keywords(_ v: Vocab) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text("Your keywords").font(.system(size: 13, weight: .semibold))
                Spacer()
                Button { editing = KeywordDraft(word: "", values: []) } label: { Label("New Keyword", systemImage: "plus") }
                    .buttonStyle(.borderless)
            }
            Text("A keyword is a word of your own that stands for a set of tags, for every font at once. No AI, no retagging.")
                .font(.system(size: 12)).foregroundStyle(Theme.muted)
            ForEach(v.keywords) { k in
                HStack(alignment: .firstTextBaseline) {
                    Button(k.word) { model.query = k.word; dismiss() }.buttonStyle(.link)
                    Text("means " + k.values.joined(separator: ", ")).foregroundStyle(Theme.muted)
                    Spacer()
                    Button("Edit") { editing = KeywordDraft(word: k.word, values: k.values) }.buttonStyle(.borderless)
                    Button {
                        Task { try? await model.engine.deleteKeyword(k.word); await load() }
                    } label: { Image(systemName: "trash") }
                    .buttonStyle(.borderless)
                    .help("Delete this keyword")
                }
                .font(.system(size: 13))
            }
        }
    }

    @ViewBuilder
    private func section(_ title: String, _ values: [TagCount], note: String? = nil) -> some View {
        let shown = values.filter { filter.isEmpty || $0.value.localizedCaseInsensitiveContains(filter) }
        if !shown.isEmpty {
            VStack(alignment: .leading, spacing: 8) {
                Text(title).font(.system(size: 13, weight: .semibold))
                if let note { Text(note).font(.system(size: 12)).foregroundStyle(Theme.muted) }
                WrapLayout(spacing: 6) {
                    ForEach(shown) { t in
                        Button {
                            model.query = t.value
                            dismiss()
                        } label: {
                            HStack(spacing: 4) {
                                Text(t.value.replacingOccurrences(of: "-", with: " "))
                                Text("\(t.count)").font(Theme.mono).foregroundStyle(Theme.muted)
                            }
                            .font(.system(size: 12))
                            .padding(.horizontal, 9).padding(.vertical, 4)
                            .background(Capsule().fill(Theme.field))
                            .opacity(t.count == 0 ? 0.5 : 1)
                        }
                        .buttonStyle(.plain)
                        .help(t.count == 0 ? "No font has this tag yet" : "Search for \(t.value)")
                    }
                }
            }
        }
    }
}

struct KeywordDraft: Identifiable {
    var word: String
    var values: [String]
    var id: String { word.isEmpty ? "new" : word }
}

/// Pick the tags a new word should mean.
struct KeywordEditor: View {
    @State var draft: KeywordDraft
    let vocab: Vocab?
    let saved: () async -> Void
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    @State private var filter = ""
    @State private var error: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(draft.word.isEmpty ? "New Keyword" : "“\(draft.word)” means…").font(.system(size: 15, weight: .semibold))
            TextField("Word, e.g. pastel", text: $draft.word).textFieldStyle(.roundedBorder)
            if !draft.values.isEmpty {
                WrapLayout(spacing: 6) {
                    ForEach(draft.values, id: \.self) { v in
                        Button { draft.values.removeAll { $0 == v } } label: {
                            HStack(spacing: 4) { Text(v); Image(systemName: "xmark").font(.system(size: 8, weight: .bold)) }
                                .font(.system(size: 12)).padding(.horizontal, 9).padding(.vertical, 4)
                                .background(Capsule().fill(Theme.ink)).foregroundStyle(Theme.inkOn)
                        }
                        .buttonStyle(.plain)
                    }
                }
            } else {
                Text("Pick the tags this word stands for.").foregroundStyle(Theme.muted).font(.system(size: 12))
            }
            TextField("Find a tag", text: $filter).textFieldStyle(.roundedBorder)
            ScrollView {
                WrapLayout(spacing: 6) {
                    ForEach(choices, id: \.self) { v in
                        Button { if !draft.values.contains(v) { draft.values.append(v) } } label: {
                            Text(v).font(.system(size: 12)).padding(.horizontal, 9).padding(.vertical, 4)
                                .background(Capsule().fill(Theme.field))
                        }
                        .buttonStyle(.plain)
                    }
                }
            }
            .frame(height: 200)
            if let error { Text(error).font(.system(size: 12)).foregroundStyle(.red) }
            HStack {
                Spacer()
                Button("Cancel") { dismiss() }
                Button("Save") { save() }
                    .keyboardShortcut(.defaultAction)
                    .disabled(draft.word.trimmingCharacters(in: .whitespaces).count < 2 || draft.values.isEmpty)
            }
        }
        .padding(20)
        .frame(width: 460)
    }

    private var choices: [String] {
        let all = (vocab?.facets.flatMap { $0.values.map(\.value) } ?? []) + (vocab?.extra.map(\.value) ?? [])
        return all.filter { !draft.values.contains($0) && (filter.isEmpty || $0.localizedCaseInsensitiveContains(filter)) }
    }

    private func save() {
        Task {
            do {
                _ = try await model.engine.saveKeyword(draft.word, values: draft.values)
                await saved()
                model.scheduleSearch(immediate: true)
                dismiss()
            } catch {
                self.error = error.localizedDescription
            }
        }
    }
}
