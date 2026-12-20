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
                }
                header
                if model.results.isEmpty && !model.searching && !(model.image?.loading ?? false) {
                    empty
                } else {
                    LazyVGrid(columns: columns, alignment: .leading, spacing: 4) {
                        ForEach(model.results) { font in
                            FontCard(font: font, selected: model.selection == font.id)
                        }
                    }
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 18)
            .animation(reduceMotion ? nil : .easeOut(duration: 0.28), value: model.image != nil)
        }
        .scrollContentBackground(.hidden)
    }

    private var header: some View {
        HStack(alignment: .firstTextBaseline, spacing: 6) {
            Text(countText).foregroundStyle(Theme.muted)
            if !model.query.isEmpty {
                Text("for").foregroundStyle(Theme.muted)
                Text(model.query).foregroundStyle(Theme.text)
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
        if model.results.isEmpty && model.searching && model.image == nil { return "Searching" }
        if model.image?.loading == true { return "Reading the picture…" }
        let n = model.results.count
        let what = model.source == .all ? "" : " in \(model.source.title)"
        if model.query.isEmpty && model.image == nil { return "\(n) font\(n == 1 ? "" : "s")\(what)" }
        return "\(n) match\(n == 1 ? "" : "es")\(what)"
    }

    private var empty: some View {
        VStack(spacing: 6) {
            Text(model.source == .favorites && model.query.isEmpty ? "No favorites yet" : "No matches")
                .font(.system(size: 15, weight: .medium))
            Text(model.source == .favorites && model.query.isEmpty
                 ? "Star a font in its details to keep it here."
                 : "Try fewer words, or other words for the same feeling.")
                .foregroundStyle(Theme.muted)
        }
        .frame(maxWidth: .infinity)
        .padding(.top, 80)
    }
}

struct FontCard: View {
    let font: FontResult
    let selected: Bool
    @Environment(AppModel.self) private var model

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
