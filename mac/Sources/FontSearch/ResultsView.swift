import SwiftUI

struct ResultsView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    private let columns = [GridItem(.adaptive(minimum: 250, maximum: 420), spacing: 8, alignment: .top)]

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                if let image = model.image {
                    ImageBanner(query: image)
                        .transition(reduceMotion ? .opacity : .opacity.combined(with: .offset(y: 6)))
                } else {
                    SearchModeBar()
                }
                if model.vibe != nil {
                    VibePanel()
                    DirectionTabs()
                } else if model.vibeBusy != nil {
                    VibePending()
                } else if let p = model.vibeProblem, model.image == nil {
                    ProblemLine(problem: p).padding(.horizontal, 12)
                }
                header
                if model.shownResults.isEmpty && !model.searching && !(model.image?.loading ?? false) && model.vibeBusy == nil {
                    empty
                } else {
                    LazyVGrid(columns: columns, alignment: .leading, spacing: 4) {
                        ForEach(model.shownResults) { font in
                            FontCard(font: font, selected: model.selection == font.id)
                        }
                    }
                    .opacity(model.vibeBusy != nil && model.vibe != nil ? 0.5 : 1)
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 18)
            .animation(reduceMotion ? nil : .easeOut(duration: 0.28), value: model.image != nil)
            .animation(reduceMotion ? nil : .easeOut(duration: 0.2), value: model.vibe?.id)
        }
        .scrollContentBackground(.hidden)
    }

    private var header: some View {
        HStack(alignment: .firstTextBaseline, spacing: 6) {
            Text(countText).foregroundStyle(Theme.muted)
            if let d = model.currentDirection {
                Text("in").foregroundStyle(Theme.muted)
                Text(d.title).foregroundStyle(Theme.text)
            } else if !model.query.isEmpty {
                Text("for").foregroundStyle(Theme.muted)
                Text(model.query).foregroundStyle(Theme.text).lineLimit(1)
            }
            if model.searching || (model.image?.loading ?? false) {
                ProgressView().controlSize(.mini).padding(.leading, 4)
            }
            Spacer()
        }
        .font(.system(size: 13, weight: .medium))
        .padding(.horizontal, 12)
    }

    private var countText: String {
        if model.shownResults.isEmpty && model.searching && model.image == nil { return "Searching" }
        if model.image?.loading == true { return "Reading the picture…" }
        let n = model.shownResults.count
        let what = model.source == .all ? "" : " in \(model.source.title)"
        if model.query.isEmpty && model.image == nil { return "\(n) font\(n == 1 ? "" : "s")\(what)" }
        return "\(n) match\(n == 1 ? "" : "es")\(what)"
    }

    private var empty: some View {
        VStack(spacing: 10) {
            if let reason = model.vibe?.emptyReason {
                Text("No matches").font(.system(size: 15, weight: .medium))
                Text(reason).foregroundStyle(Theme.muted).multilineTextAlignment(.center).frame(maxWidth: 440)
            } else if model.source == .favorites && model.query.isEmpty {
                Text("No favorites yet").font(.system(size: 15, weight: .medium))
                Text("Star a font in its details to keep it here.").foregroundStyle(Theme.muted)
            } else {
                Text("No matches").font(.system(size: 15, weight: .medium))
                let unknown = model.understood?.unknown ?? []
                if let word = unknown.first {
                    Text(unknown.count == 1
                         ? "No font is tagged or described with “\(word)” yet."
                         : "No font is tagged or described with “\(unknown.joined(separator: "”, “"))” yet.")
                        .foregroundStyle(Theme.muted).multilineTextAlignment(.center)
                    HStack(spacing: 10) {
                        Button("Teach “\(word)”…") { model.teachWord = word; model.showTags = true }
                            .help("Tell Font Search which tags this word means, for every font")
                        if model.vibeAvailable {
                            Button("Try Vibe Search") { model.runVibe(model.query) }
                                .help("Let Claude interpret the whole description")
                        }
                    }
                    .padding(.top, 4)
                } else {
                    Text("Try fewer words, or other words for the same feeling.").foregroundStyle(Theme.muted)
                }
                Button("Browse All Tags") { model.showTags = true }.buttonStyle(.link)
            }
        }
        .frame(maxWidth: .infinity)
        .padding(.top, 80)
    }
}

struct FontCard: View {
    let font: FontResult
    let selected: Bool
    @Environment(AppModel.self) private var model

    /// Inside a direction's own tab its name is already on screen; drop it from the line.
    private func shortWhy(_ why: String) -> String {
        guard let d = model.currentDirection, why.hasPrefix(d.title + ": ") else { return why }
        let rest = why.dropFirst(d.title.count + 2)
        return rest.prefix(1).uppercased() + rest.dropFirst()
    }

    var body: some View {
        Button {
            model.selection = font.id
        } label: {
            VStack(alignment: .leading, spacing: 10) {
                Text(model.sample)
                    .font(FontRegistry.font(font.preview, size: model.previewSize))
                    .lineLimit(1)
                    .truncationMode(.tail)
                    .foregroundStyle(Theme.text)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .frame(height: model.previewSize * 1.3, alignment: .leading)
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    Text(font.name).font(.system(size: 12, weight: .medium)).lineLimit(1)
                    if font.favorite {
                        Image(systemName: "star.fill").font(.system(size: 9)).foregroundStyle(Theme.muted)
                    }
                    Spacer(minLength: 4)
                    Text(font.hint).font(Theme.mono).foregroundStyle(Theme.muted).lineLimit(1)
                }
                if model.vibe != nil, let why = font.why, !why.isEmpty {
                    Text(shortWhy(why))
                        .font(.system(size: 11))
                        .foregroundStyle(Theme.muted)
                        .lineLimit(2)
                        .fixedSize(horizontal: false, vertical: true)
                        .help(why)
                }
            }
            .padding(.horizontal, 16)
            .padding(.top, 16)
            .padding(.bottom, 14)
        }
        .buttonStyle(PressStyle(selected: selected, corner: 14))
        .contextMenu {
            Button(font.favorite ? "Remove from Favorites" : "Add to Favorites") { model.toggleFavorite(font.id) }
            Button("Copy Name") { model.copyName(font.name) }
            if let path = font.previewPath { Button("Show in Finder") { model.reveal(path) } }
        }
        .draggable(font.name)
        .accessibilityLabel("\(font.name), \(font.hint)")
    }
}

private struct ImageBanner: View {
    let query: ImageQuery
    @Environment(AppModel.self) private var model

    var body: some View {
        HStack(alignment: .top, spacing: 24) {
            Image(nsImage: query.image)
                .resizable()
                .aspectRatio(contentMode: .fill)
                .frame(width: 120, height: 150)
                .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                .shadow(color: .black.opacity(0.12), radius: 10, y: 4)
                .accessibilityLabel("The picture you searched with")
            VStack(alignment: .leading, spacing: 10) {
                Text("Claude reads this as").font(Theme.mono).foregroundStyle(Theme.muted)
                if query.loading {
                    Text("Looking at the lettering…").font(.system(size: 18)).foregroundStyle(Theme.muted)
                } else {
                    Text(query.reading).font(.system(size: 18)).fixedSize(horizontal: false, vertical: true)
                    VStack(alignment: .leading, spacing: 4) {
                        ForEach(facetOrder.filter { !(query.facets[$0.key] ?? []).isEmpty }, id: \.key) { f in
                            HStack(alignment: .firstTextBaseline, spacing: 12) {
                                Text(f.label).foregroundStyle(Theme.muted).frame(width: 52, alignment: .leading)
                                Text((query.facets[f.key] ?? []).joined(separator: ", "))
                            }
                        }
                    }
                    .font(.system(size: 13))
                    if let like = query.resembles.first {
                        Text("Closest well-known font: \(like)").foregroundStyle(Theme.muted).font(.system(size: 12))
                    }
                }
            }
            Spacer(minLength: 0)
            Button("Clear") { model.clearImage() }
                .buttonStyle(.borderless)
                .foregroundStyle(Theme.muted)
        }
        .padding(.horizontal, 12)
        .padding(.bottom, 12)
    }
}
