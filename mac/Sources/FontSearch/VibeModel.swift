import AppKit
import SwiftUI

/// Vibe Search in the app: when to ask Claude, what to show while it thinks, and every edit after.
/// Plain searches never leave the Mac; a Vibe request only happens when the person presses Return.
extension AppModel {
    /// The fonts the grid shows: the selected direction's, the blended Vibe list, or plain results.
    var shownResults: [FontResult] {
        guard let v = vibe, v.isSession else { return results }
        if let id = vibeDirection, let d = v.directions?.first(where: { $0.id == id }) { return d.results ?? [] }
        return v.results ?? []
    }

    var currentDirection: VibeDirection? {
        guard let id = vibeDirection else { return nil }
        return vibe?.directions?.first { $0.id == id }
    }

    var vibeAvailable: Bool { (vibeSettings?.vibeEnabled ?? true) }

    // MARK: Submitting

    /// Return in the search field. Auto asks the local intent check first; Literal never calls Claude.
    func submitSearch() {
        let text = query.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty, image == nil else { return }
        switch mode {
        case .literal:
            scheduleSearch(immediate: true)
        case .vibe:
            runVibe(text)
        case .auto:
            Task {
                guard let intent = try? await engine.vibeIntent(text) else { return }
                intentHint = intent
                if intent.mode == "vibe" && vibeAvailable { runVibe(text) }
            }
        }
    }

    /// Show "Press Return to interpret" while typing something conceptual. Local, no AI.
    func updateIntentHint(_ text: String) {
        guard mode == .auto, !text.isEmpty else { intentHint = nil; return }
        Task {
            let hint = try? await engine.vibeIntent(text)
            if query == text { intentHint = hint }
        }
    }

    func runVibe(_ text: String, regenerate: Bool = false) {
        guard vibeAvailable else {
            vibeProblem = VibeErrorInfo(code: "disabled", message: "Vibe Search is turned off in Settings.")
            return
        }
        if !(vibeSettings?.vibeConsent ?? false) {
            pendingVibe = text
            showConsent = true
            return
        }
        vibeRequest += 1
        let rid = vibeRequest
        vibeBusy = regenerate ? "Finding new directions…" : "Interpreting your search…"
        vibeProblem = nil
        Task {
            defer { if rid == vibeRequest { vibeBusy = nil } }
            do {
                let r = try await engine.vibeInterpret(text, filters: effectiveFilters, regenerate: regenerate, requestId: rid)
                guard rid == vibeRequest, query.trimmingCharacters(in: .whitespacesAndNewlines) == text else { return }
                take(r, newSession: true)
            } catch {
                guard rid == vibeRequest else { return }
                vibeProblem = VibeErrorInfo(code: "failed", message: error.localizedDescription)
            }
        }
    }

    /// The filters that apply right now, including the sidebar's kind or favorites.
    var effectiveFilters: SearchFilters {
        var f = filters
        switch source {
        case .all, .recent: break
        case .favorites: f.favorites = true
        case .kind(let k): f.kind = k
        }
        return f
    }

    /// One place that turns an answer into what the window shows. Never pretends Claude succeeded.
    private func take(_ r: VibeResponse, newSession: Bool) {
        if r.isSession {
            if newSession { vibeDirection = nil }
            if let id = vibeDirection, !(r.directions ?? []).contains(where: { $0.id == id }) { vibeDirection = nil }
            vibe = r
            vibeProblem = r.ok ? nil : r.error
            // For checking the app without clicking: --args -initialDirection 2
            let pick = UserDefaults.standard.integer(forKey: "initialDirection")
            if newSession, pick > 0, let ds = r.directions, pick <= ds.count { vibeDirection = ds[pick - 1].id }
            let shown = shownResults
            if selection == nil || !shown.contains(where: { $0.id == selection }) { selection = shown.first?.id }
            return
        }
        // No session: a refusal or a failure. Keep the person's query; show plain results if we got them.
        if let e = r.error {
            if e.code == "consent_required" {
                pendingVibe = query
                showConsent = true
            } else {
                vibeProblem = e
            }
        }
        if let res = r.results, newSession {
            vibe = nil
            results = res
            understood = r.understood
            selection = res.first?.id
        }
    }

    // MARK: Consent

    func acceptVibeConsent() {
        Task {
            if let s = try? await engine.setVibeSettings(["vibe_consent": true]) { vibeSettings = s }
            if let text = pendingVibe { runVibe(text) }
            pendingVibe = nil
        }
    }

    func declineVibeConsent() {
        pendingVibe = nil
        vibeProblem = VibeErrorInfo(code: "consent_declined",
                                    message: "Vibe Search wasn't used. These are ordinary results from your Mac.")
    }

    func setVibeSetting(_ key: String, _ on: Bool) {
        Task {
            do { vibeSettings = try await engine.setVibeSettings([key: on]) } catch { notice = error.localizedDescription }
            if key == "vibe_enabled", !on { leaveVibe(keepMode: true) }
        }
    }

    func clearVibeCache() {
        Task {
            try? await engine.clearVibeCache()
            vibeSettings = try? await engine.vibeSettings()
        }
    }

    // MARK: Leaving Vibe

    /// Back to plain results for the same words.
    func leaveVibe(keepMode: Bool = false) {
        vibeRequest += 1    // anything still on its way is now stale
        vibe = nil
        vibeDirection = nil
        vibeBusy = nil
        vibeProblem = nil
        if !keepMode { mode = .literal }
        scheduleSearch(immediate: true)
    }

    // MARK: Local edits (no AI)

    private var sessionId: String? { vibe?.isSession == true ? vibe?.id : nil }

    /// Weight, add, remove, unwanted, lock. Results re-rank on the Mac; Claude isn't asked again.
    func vibeEdit(_ ops: [[String: Any]]) {
        guard let sid = sessionId else { return }
        vibeRequest += 1
        let rid = vibeRequest
        Task {
            do {
                let r = try await engine.vibeEdit(sid, ops: ops, requestId: rid)
                if rid == vibeRequest { take(r, newSession: false) }
            } catch {
                if rid == vibeRequest { notice = error.localizedDescription }
            }
        }
    }

    func rerunVibeForFilters() {
        guard let sid = sessionId else { return }
        vibeRequest += 1
        let rid = vibeRequest
        let f = effectiveFilters
        Task {
            if let r = try? await engine.vibeEdit(sid, ops: [], filters: f, requestId: rid), rid == vibeRequest {
                take(r, newSession: false)
            }
        }
    }

    /// The direction an edit applies to: the selected one, or every direction on All matches.
    var editTarget: String { vibeDirection ?? "all" }

    func setWeight(_ a: VibeAttribute, _ w: Double) {
        vibeEdit([["op": "weight", "value": a.value, "weight": w, "direction": editTarget]])
    }

    func toggleAvoid(_ a: VibeAttribute) {
        vibeEdit([["op": a.avoid ? "want" : "avoid", "value": a.value, "direction": editTarget]])
    }

    func toggleLock(_ a: VibeAttribute) {
        vibeEdit([["op": "lock", "value": a.value, "locked": !a.locked, "direction": editTarget]])
    }

    func removeAttribute(_ a: VibeAttribute) {
        vibeEdit([["op": "remove", "value": a.value, "direction": editTarget]])
    }

    func addAttribute(_ text: String, avoid: Bool = false) {
        let v = text.trimmingCharacters(in: .whitespaces).lowercased()
        guard !v.isEmpty else { return }
        var ops: [[String: Any]] = [["op": "add", "value": v, "weight": 0.8, "direction": editTarget]]
        if avoid { ops.append(["op": "avoid", "value": v, "direction": editTarget]) }
        vibeEdit(ops)
    }

    /// Attributes for the chips: the direction's own, or on All matches every direction's, merged.
    var chipAttributes: [VibeAttribute] {
        guard let v = vibe, v.isSession else { return [] }
        if let d = currentDirection { return d.attributes }
        var seen: [String: VibeAttribute] = [:]
        var order: [String] = []
        for d in v.directions ?? [] {
            for a in d.attributes where seen[a.value] == nil || a.weight > seen[a.value]!.weight {
                if seen[a.value] == nil { order.append(a.value) }
                seen[a.value] = a
            }
        }
        return order.compactMap { seen[$0] }.sorted { ($0.avoid ? 1 : 0, -$0.weight) < ($1.avoid ? 1 : 0, -$1.weight) }
    }

    // MARK: Claude again (refine, brief, regenerate)

    func refine(_ instruction: String, onlySelected: Bool) {
        let text = instruction.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let sid = sessionId, !text.isEmpty else { return }
        callClaude("Refining…") { rid in
            try await self.engine.vibeRefine(sid, instruction: text, direction: onlySelected ? self.vibeDirection : nil, requestId: rid)
        }
    }

    func combine(_ a: VibeDirection, with b: VibeDirection) {
        guard let sid = sessionId else { return }
        callClaude("Combining directions…") { rid in
            try await self.engine.vibeRefine(sid, instruction: "Combine \(a.title) and \(b.title).", direction: nil,
                                             combine: [a.title, b.title], requestId: rid)
        }
    }

    func applyBrief(_ brief: String) {
        guard let sid = sessionId else { return }
        callClaude("Reading your brief…") { rid in
            try await self.engine.vibeRefine(sid, instruction: "", direction: nil, brief: brief, requestId: rid)
        }
    }

    func regenerate() {
        guard let sid = sessionId else { return }
        callClaude("Finding new directions…") { rid in
            try await self.engine.vibeStep("regenerate", sid, requestId: rid)
        }
    }

    func vibeStep(_ action: String) {
        guard let sid = sessionId else { return }
        vibeRequest += 1
        let rid = vibeRequest
        Task {
            if let r = try? await engine.vibeStep(action, sid, requestId: rid), rid == vibeRequest {
                take(r, newSession: false)
            }
        }
    }

    private func callClaude(_ status: String, _ call: @escaping @MainActor (Int) async throws -> VibeResponse) {
        guard vibeSettings?.vibeConsent ?? false else { pendingVibe = nil; showConsent = true; return }
        vibeRequest += 1
        let rid = vibeRequest
        vibeBusy = status
        vibeProblem = nil
        Task {
            defer { if rid == vibeRequest { vibeBusy = nil } }
            do {
                let r = try await call(rid)
                if rid == vibeRequest { take(r, newSession: false) }
            } catch {
                if rid == vibeRequest { vibeProblem = VibeErrorInfo(code: "failed", message: error.localizedDescription) }
            }
        }
    }

    func saveDirectionAsKeyword(_ d: VibeDirection) {
        guard let sid = sessionId else { return }
        Task {
            do {
                let k = try await engine.saveDirectionKeyword(sid, direction: d.id, word: d.title)
                notice = "“\(k.word)” is now a keyword. Search for it any time; it means \(k.values.joined(separator: ", "))."
            } catch {
                notice = error.localizedDescription
            }
        }
    }
}
