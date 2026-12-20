import SwiftUI

struct InspectorView: View {
    @Environment(AppModel.self) private var model
    @State private var editing = false
    @State private var newFacet = "mood"
    @State private var newValue = ""

    var body: some View {
        Group {
            if let d = model.detail {
                ScrollView {
                    content(d).padding(22)
                }
            } else {
                Text("Select a font").foregroundStyle(Theme.muted)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        }
        .background(Theme.bg)
        .onChange(of: model.selection) { editing = false }
    }

    @ViewBuilder
    private func content(_ d: FamilyDetail) -> some View {
        let regular = d.regular?.font ?? FontRef(psName: nil, path: nil)
        VStack(alignment: .leading, spacing: 18) {
            VStack(alignment: .leading, spacing: 6) {
                Text(d.name)
                    .font(FontRegistry.font(regular, size: 44))
                    .lineLimit(3)
                    .minimumScaleFactor(0.5)
                    .textSelection(.enabled)
                Text(meta(d)).font(Theme.mono).foregroundStyle(Theme.muted)
            }

            if let desc = d.description, !desc.isEmpty {
                Text(desc).font(.system(size: 14)).lineSpacing(3).fixedSize(horizontal: false, vertical: true)
            }

            tags(d)

            Text("ABCDEFGHIJKLM\nNOPQRSTUVWXYZ\nabcdefghijklm\n0123456789 åäö &?!")
                .font(FontRegistry.font(regular, size: 20))
                .lineSpacing(4)
                .padding(.top, 14)
                .frame(maxWidth: .infinity, alignment: .leading)
                .overlay(alignment: .top) { Divider() }

            if d.styles.count > 1 {
                VStack(alignment: .leading, spacing: 10) {
                    Text("\(d.styles.count) styles").font(Theme.mono).foregroundStyle(Theme.muted)
                    ForEach(d.styles) { s in
                        HStack(alignment: .firstTextBaseline) {
                            Text(s.styleName ?? s.fullName ?? "Style")
                                .font(FontRegistry.font(s.font, size: 20))
                                .lineLimit(1)
                            Spacer()
                            Text("\(s.weight ?? 400)").font(Theme.mono).foregroundStyle(Theme.muted)
                        }
                        .contextMenu { Button("Show in Finder") { model.reveal(s.path) } }
                    }
                }
            }

            VStack(spacing: 8) {
                Button {
                    if let p = d.regular?.path { model.reveal(p) }
                } label: {
                    Text("Show in Finder").lineLimit(1).frame(maxWidth: .infinity)
                }
                .buttonStyle(InkButton(primary: true))
                HStack(spacing: 8) {
                    Button { model.copyName(d.name) } label: {
                        Text("Copy name").lineLimit(1).frame(maxWidth: .infinity)
                    }
                    .buttonStyle(InkButton(primary: false))
                    Button { model.toggleFavorite(d.id) } label: {
                        Label(d.favorite ? "Favorited" : "Favorite", systemImage: d.favorite ? "star.fill" : "star")
                            .lineLimit(1).frame(maxWidth: .infinity)
                    }
                    .buttonStyle(InkButton(primary: false))
                }
            }
            .padding(.top, 6)
        }
    }

    private func meta(_ d: FamilyDetail) -> String {
        var bits = ["\(d.styleCount) style\(d.styleCount == 1 ? "" : "s")"]
        if let a = d.weightMin, let b = d.weightMax, a != b { bits.append("\(a)–\(b)") }
        if d.axes != nil { bits.append("variable") }
        if let f = d.foundry, !f.isEmpty { bits.append(f) }
        if d.swedish == 1 { bits.append("åäö") }
        return bits.joined(separator: " · ")
    }

    @ViewBuilder
    private func tags(_ d: FamilyDetail) -> some View {
        VStack(alignment: .leading, spacing: 7) {
            ForEach(facetOrder.filter { !(d.tags[$0.key] ?? []).isEmpty }, id: \.key) { f in
                HStack(alignment: .firstTextBaseline, spacing: 12) {
                    Text(f.label).foregroundStyle(Theme.muted).frame(width: 46, alignment: .leading)
                    if editing {
                        FlowTags(values: d.tags[f.key] ?? []) { model.removeTag(f.key, $0) }
                    } else {
                        Text((d.tags[f.key] ?? []).joined(separator: ", "))
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
            }
            if d.tags.isEmpty {
                Text("Not described yet.").foregroundStyle(Theme.muted)
            }
            if editing {
                HStack(spacing: 6) {
                    Picker("Group", selection: $newFacet) {
                        ForEach(facetOrder, id: \.key) { Text($0.label).tag($0.key) }
                    }
                    .labelsHidden()
                    .frame(width: 90)
                    TextField("Add a tag", text: $newValue)
                        .textFieldStyle(.roundedBorder)
                        .onSubmit { model.addTag(newFacet, newValue); newValue = "" }
                }
                Text("Your edits stay, even if the fonts are described again.")
                    .font(.system(size: 11)).foregroundStyle(Theme.muted)
            }
            Button(editing ? "Done" : "Edit tags") { editing.toggle() }
                .buttonStyle(.link)
                .foregroundStyle(Theme.muted)
                .font(.system(size: 12))
        }
        .font(.system(size: 13))
    }
}

/// Tags you can remove one by one, wrapping onto new lines.
private struct FlowTags: View {
    let values: [String]
    let remove: (String) -> Void

    var body: some View {
        WrapLayout(spacing: 4) {
            ForEach(values, id: \.self) { v in
                Button { remove(v) } label: {
                    HStack(spacing: 4) {
                        Text(v)
                        Image(systemName: "xmark").font(.system(size: 8, weight: .bold)).foregroundStyle(Theme.muted)
                    }
                    .padding(.horizontal, 8)
                    .padding(.vertical, 3)
                    .background(Capsule().fill(Theme.field))
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Remove \(v)")
            }
        }
    }
}

/// Lays children out left to right, wrapping when a row is full.
struct WrapLayout: Layout {
    var spacing: CGFloat = 4

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let width = proposal.width ?? .infinity
        var x: CGFloat = 0, y: CGFloat = 0, row: CGFloat = 0, widest: CGFloat = 0
        for v in subviews {
            let s = v.sizeThatFits(.unspecified)
            if x + s.width > width, x > 0 { y += row + spacing; x = 0; row = 0 }
            x += s.width + spacing
            row = max(row, s.height)
            widest = max(widest, x)
        }
        return CGSize(width: min(widest, width), height: y + row)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        var x = bounds.minX, y = bounds.minY, row: CGFloat = 0
        for v in subviews {
            let s = v.sizeThatFits(.unspecified)
            if x + s.width > bounds.maxX, x > bounds.minX { y += row + spacing; x = bounds.minX; row = 0 }
            v.place(at: CGPoint(x: x, y: y), proposal: ProposedViewSize(s))
            x += s.width + spacing
            row = max(row, s.height)
        }
    }
}

/// The two button looks from the design: graphite ink, and a quiet field.
struct InkButton: ButtonStyle {
    var primary: Bool

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 13, weight: primary ? .medium : .regular))
            .foregroundStyle(primary ? Theme.inkOn : Theme.text)
            .padding(.horizontal, 12)
            .frame(height: 32)
            .background(RoundedRectangle(cornerRadius: 9, style: .continuous).fill(primary ? Theme.ink : Theme.field))
            .opacity(configuration.isPressed ? 0.8 : 1)
            .animation(.easeOut(duration: 0.12), value: configuration.isPressed)
    }
}
