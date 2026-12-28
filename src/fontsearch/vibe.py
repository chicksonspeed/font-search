"""Vibe Search: understand an imagined world, then rank the local library against it.

Layers, each separate:
  1. detect_intent   - local, no AI: is this a plain search or a creative brief?
  2. interpret       - one Claude request: brief + three directions (vibe_prompt.py)
  3. validation      - vibe_models.validate maps the answer onto the vocabulary
  4. constraints     - hard requirements parsed locally and checked against font metadata
  5. rank_direction  - local weighted ranking per direction, plus diversity
  6. explain         - "why this font", built only from indexed facts
Sessions, caching and settings live in vibe_session.py.
"""

from __future__ import annotations

import math
import re
import sqlite3
from dataclasses import dataclass, field

from . import embed, search
from .search import Filters, Index, Result, build_index, structural, _attach_preview_styles, _names_match
from .vibe_models import Attribute, Direction, Interpretation, InvalidInterpretation, to_values, validate
from .vocab import ALL_VALUES, FACET_WEIGHT, STOPWORDS, analyse, normalise

# ------------------------------------------------------------------ 1. intent

_CREATIVE = re.compile(
    r"\b(if|imagine|imagined|what would|as if|run by|designed by|owned by|made by|written by|inside|for (?:a|an|the|my|some)"
    r"|that (?:feels|smells|sounds|looks|tastes)|feels like|smells like|sounds like|tastes like|looks like"
    r"|suitable for|who|whose|discovering|having an?|going through|in the style of|meets|crossed with|mixed with"
    r"|but|without looking|vibes?|energy|aesthetic|fever dream|went to|opened|launched"
    r"|responsible for|from (?:a|an|the)|of (?:a|an|the)|at (?:a|an|the)|on (?:a|an|the))\b", re.I)


@dataclass
class Intent:
    mode: str                     # "literal" or "vibe"
    coverage: float               # share of content words the library understands
    reasons: list[str] = field(default_factory=list)
    font_name: str | None = None

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def detect_intent(text: str, idx: Index | None = None, con: sqlite3.Connection | None = None) -> Intent:
    """Cheap, local, no AI. Length alone never decides."""
    q = normalise(text)
    if not q:
        return Intent("literal", 1.0, ["empty"])
    if idx is None and con is not None:
        idx = build_index(con)
    known = idx.known_extra if idx else set()
    keywords = idx.keywords if idx else {}
    words = [w for w in re.split(r"[\s,.;:!?()\"']+", q) if w and w not in STOPWORDS and len(w) > 1]
    a = analyse(q, keywords, known)
    uncovered = [w for w in a["leftover"] if w not in STOPWORDS]
    # A family name the user has installed is a plain lookup ("Helvetica", "Arial Bold").
    if idx and len(q.split()) <= 4:
        for fam in idx.fams.values():
            n = normalise(fam["name"])
            if len(n) >= 3 and _names_match(q, n) and (uncovered or q == n):
                return Intent("literal", 1.0, ["font name"], fam["name"])
    content = max(len(words), 1)
    coverage = max(0.0, 1.0 - len(uncovered) / content)
    reasons: list[str] = []
    marker = _CREATIVE.search(q)
    if marker:
        reasons.append(f"phrase '{marker.group(0)}'")
    if uncovered:
        reasons.append("not in the vocabulary: " + ", ".join(uncovered[:5]))
    # Concepts that pull in different directions ("elegant funeral for a disco ball").
    facets = {ALL_VALUES.get(v, "extra") for v in a["values"]}
    moods = [v for v in a["values"] if ALL_VALUES.get(v) == "mood"]
    tension = len(moods) >= 2 and len(a["terms"]) >= 3 and len(facets) >= 3
    if tension:
        reasons.append("several concepts combined")
    # Words that name things or places ("diner", "moon", "vampires") rather than a style
    # ("didone", "rounded"): several of them with a connecting phrase make a scene.
    scene = [t for t in a["terms"] if t not in ALL_VALUES and t.replace(" ", "-") not in ALL_VALUES
             and t not in known]
    if marker and len(scene) >= 2:
        reasons.append("describes a scene: " + ", ".join(scene[:4]))
    vibe = (
        (marker and coverage < 1.0)
        or (len(uncovered) >= 2 and coverage < 0.7)
        or (marker and len(scene) >= 2 and len(words) >= 3)
        or (tension and len(words) >= 5 and marker is not None)
    )
    return Intent("vibe" if vibe else "literal", round(coverage, 2), reasons)


# ------------------------------------------------------------------ 4. constraints

@dataclass
class Constraints:
    filters: Filters
    exclude: list[str]                       # tag values that must not appear
    applied: list[str] = field(default_factory=list)
    unsupported: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"applied": self.applied, "unsupported": self.unsupported, "exclude": self.exclude}


_HARD = [
    (r"\b(?:only|must be|has to be|just)\s+italics?\b|\bitalics? only\b", "italic", "Only fonts with italics"),
    (r"\b(?:only|must be|just)\s+variable\b|\bvariable (?:fonts? )?only\b|\bmust be a variable font\b", "variable", "Only variable fonts"),
    (r"\b(?:only|must be|just)\s+mono(?:space|spaced)?\b|\bmonospaced? only\b", "mono", "Only monospaced fonts"),
    (r"\b(?:supports?|support for|with|has|have|include|includes|including|needs?)\s+(?:the\s+)?(?:swedish|å\s*ä\s*ö|åäö)\b"
     r"|\bswedish (?:characters|letters|support)\b", "swedish", "Must have Swedish letters (å ä ö)"),
    (r"\b(?:supports?|with|has|include|includes|needs?)\s+cyrillic\b|\bcyrillic support\b", "cyrillic", "Must support Cyrillic"),
    (r"\b(?:supports?|with|has|include|includes|needs?)\s+greek\b|\bgreek support\b", "greek", "Must support Greek"),
    (r"\bnothing (?:thinner|lighter) than bold\b|\bat least bold\b|\bbold or heavier\b|\bmust be (?:bold|heavy)\b", "bold", "Bold weight or heavier"),
    (r"\b(?:must|has to|should)\s+(?:include|have)\s+lower ?case\b|\bwith lower ?case\b|\blower ?case (?:letters )?(?:required|included)\b", "lowercase", "Must include lowercase letters"),
    (r"\b(?:must|has to)\s+(?:have|come with)\s+(?:a\s+)?(?:range of\s+)?(?:several|multiple|many)\s+(?:weights|styles)\b", "styles", "Several styles in the family"),
]
_UNVERIFIABLE = [
    (r"\bfree for commercial use\b|\bcommercial(?:ly)? (?:use|licen[cs]e)\b|\blicen[cs]e\b", "Licence terms (not in font files)"),
    (r"\bemoji\b", "Colour emoji support"),
    (r"\bkerning\b", "Kerning quality"),
    (r"\bligatures? (?:required|must)\b|\bmust have ligatures\b", "Ligature support"),
]


def parse_constraints(text: str, base: Filters | None = None, extra_texts: list[str] | None = None,
                      keywords=None, known=None) -> Constraints:
    """Explicit requirements -> verifiable filters. Only what font metadata can prove is enforced."""
    f = Filters(**(base.__dict__ if base else {}))
    applied: list[str] = []
    unsupported: list[str] = []
    texts = [text] + list(extra_texts or [])
    for t in texts:
        tl = normalise(t)
        for pat, key, label in _HARD:
            if re.search(pat, tl):
                if key == "italic":
                    f.italic = True
                elif key == "variable":
                    f.variable = True
                elif key == "mono":
                    f.mono = True
                elif key == "swedish":
                    f.swedish = True
                elif key in ("cyrillic", "greek"):
                    f.script = key
                elif key == "bold":
                    f.min_weight = max(f.min_weight or 0, 700)
                elif key == "lowercase":
                    f.lowercase = True
                elif key == "styles":
                    f.min_styles = max(f.min_styles or 0, 3)
                if label not in applied:
                    applied.append(label)
        for pat, label in _UNVERIFIABLE:
            if re.search(pat, tl) and label not in unsupported:
                unsupported.append(label)
    exclude = search.parse_full(text, keywords, known)["excluded"]
    for v in exclude:
        label = f"No {v}"
        if label not in applied:
            applied.append(label)
    return Constraints(filters=f, exclude=exclude, applied=applied, unsupported=unsupported)


# ------------------------------------------------------------------ 2. interpret (the only AI call)

class VibeError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _classify(exc: Exception) -> VibeError:
    name = type(exc).__name__
    from . import tagger
    if isinstance(exc, tagger.MissingKey):
        return VibeError("no_key", "Vibe Search needs an Anthropic API key. Add one in Settings.")
    if "Authentication" in name or "PermissionDenied" in name:
        return VibeError("bad_key", "The API key doesn't work. Check it in Settings.")
    if "RateLimit" in name:
        return VibeError("rate_limited", "Anthropic is limiting requests right now. Wait a minute and try again.")
    if "Timeout" in name:
        return VibeError("timeout", "Claude took too long to answer. Try again.")
    if "Connection" in name:
        return VibeError("offline", "Can't reach Anthropic. Check your internet connection.")
    if isinstance(exc, InvalidInterpretation):
        return VibeError("bad_response", f"Claude's answer couldn't be used: {exc}")
    return VibeError("failed", f"Vibe Search failed: {exc}")


def call_model(model: str, user_text: str, con: sqlite3.Connection | None = None, client=None) -> dict:
    """One request, returns the raw tool input. `client` is injectable for tests."""
    from . import tagger
    from .vibe_prompt import SYSTEM, TOOL
    try:
        cl = client or tagger.client().with_options(timeout=60.0, max_retries=2)
        msg = tagger._create(
            cl, model=model, max_tokens=3000, system=SYSTEM, tools=[TOOL],
            tool_choice=tagger._tool_choice(model, TOOL["name"]),
            messages=[{"role": "user", "content": user_text}],
        )
    except Exception as exc:
        raise _classify(exc) from exc
    if con is not None:
        try:
            tagger._log(con, "vibe", model, msg.usage)
            con.commit()
        except sqlite3.Error:
            pass
    raw = tagger._tool_input(msg)
    if raw is None:
        raise VibeError("bad_response", "Claude didn't return an interpretation. Try again.")
    return raw


def interpret(raw: dict, query: str, idx: Index) -> tuple[Interpretation, list[str]]:
    try:
        return validate(raw, query, idx.known_extra, idx.keywords)
    except InvalidInterpretation as exc:
        raise _classify(exc) from exc


# ------------------------------------------------------------------ 5. ranking

STRUCTURAL = {"heavy", "bold", "fat-face", "thin", "italic-like", "monospace", "typewriter", "condensed",
              "extended", "caps-only", "dingbat"}
BASE_WEIGHTS = {"attributes": 0.40, "semantic": 0.25, "mood": 0.15, "keywords": 0.10, "structure": 0.10}
MOOD_FACETS = {"mood"}


@dataclass
class Scored:
    fid: int
    score: float
    parts: dict[str, float]
    matched: list[tuple[str, float]]        # (value, contribution)
    concept_hits: list[str]
    facts: list[str]


def _fts_concepts(con: sqlite3.Connection, words: list[str]) -> dict[int, float]:
    """Keyword relevance against descriptions and free-form tags only, so tag matches aren't counted twice."""
    words = [w for w in words if w and w not in STOPWORDS and len(w) > 2][:24]
    if not words:
        return {}
    terms = " OR ".join('"' + w.replace('"', "") + '"*' for w in words)
    try:
        rows = con.execute(
            "SELECT rowid, bm25(fts, 0.0, 0.0, 1.5, 1.5) AS r FROM fts WHERE fts MATCH ? ORDER BY r LIMIT 300",
            ("{description extra} : (" + terms + ")",),
        ).fetchall()
    except sqlite3.OperationalError:
        return {}
    if not rows:
        return {}
    best = rows[0]["r"] or -1.0
    return {r["rowid"]: (r["r"] / best if best else 0.0) for r in rows}


def _concept_words(d: Direction) -> list[str]:
    words: list[str] = []
    for phrase in d.concepts + [d.semantic_query, d.visual_reference]:
        for w in re.split(r"[^\w-]+", phrase.lower()):
            if w and w not in STOPWORDS and len(w) > 2 and w not in words:
                words.append(w)
    return words


def rank_direction(con: sqlite3.Connection, idx: Index, d: Direction, cons: Constraints,
                   semantic: bool = True, weights: dict[str, float] | None = None) -> list[Scored]:
    weights = dict(weights or BASE_WEIGHTS)
    wants, avoids = d.wants(), d.avoids()
    attr_w = [a for a in wants if a.facet not in MOOD_FACETS]
    mood_w = [a for a in wants if a.facet in MOOD_FACETS]
    kw = _fts_concepts(con, _concept_words(d))
    sims: dict[int, float] = {}
    if semantic and embed.available() and d.semantic_query:
        raw = embed.similarities(con, d.semantic_query)
        if raw:
            lo, hi = min(raw.values()), max(raw.values())
            sims = {k: (v - lo) / (hi - lo) if hi > lo else 0.0 for k, v in raw.items()}
    checkable = [a for a in wants if a.value in STRUCTURAL]
    # Drop signals this search can't use and share their weight out among the rest.
    if not sims:
        weights.pop("semantic", None)
    if not mood_w:
        weights.pop("mood", None)
    if not attr_w:
        weights.pop("attributes", None)
    if not kw:
        weights.pop("keywords", None)
    if not checkable:
        weights.pop("structure", None)
    total = sum(weights.values()) or 1.0
    weights = {k: v / total for k, v in weights.items()}

    def tag_score(attrs: list[Attribute], mine: dict) -> tuple[float, list[tuple[str, float]]]:
        s, hits = 0.0, []
        for a in attrs:
            if a.value in mine:
                facet, rank = mine[a.value]
                c = a.weight * FACET_WEIGHT.get(facet, 1.0) / (1 + 0.35 * rank) * idx.idf(a.value)
                s += c
                hits.append((a.value, c))
        return s, hits

    # The best possible tag score, so each part runs 0..1 and parts are comparable.
    def ceiling(attrs):
        return sum(a.weight * FACET_WEIGHT.get(a.facet, 1.0) * idx.idf(a.value) for a in attrs) or 1.0
    a_max, m_max = ceiling(attr_w), ceiling(mood_w)
    avoid_max = sum(a.weight for a in avoids) or 1.0
    hard_ex = set(cons.exclude) | {a.value for a in avoids if a.hard}

    out: list[Scored] = []
    for fid, fam in idx.fams.items():
        mine = idx.lookup.get(fid, {})
        if hard_ex and any(v in mine for v in hard_ex):
            continue
        a_s, a_hits = tag_score(attr_w, mine)
        m_s, m_hits = tag_score(mood_w, mine)
        # sqrt: matching half of what a direction asks for is already a decent match
        parts = {"attributes": math.sqrt(min(1.0, a_s / a_max)), "mood": math.sqrt(min(1.0, m_s / m_max)),
                 "keywords": kw.get(fid, 0.0), "semantic": sims.get(fid, 0.0)}
        facts: list[str] = []
        if checkable:
            yes = no = tot = 0.0
            for a in checkable:
                v = structural(fam, a.value)
                if v is None:
                    continue
                tot += a.weight
                if v:
                    yes += a.weight
                    facts.append(a.value)
                else:
                    no += a.weight
            parts["structure"] = max(0.0, (yes - 0.5 * no) / tot) if tot else 0.0
        base = sum(weights[k] * parts.get(k, 0.0) for k in weights)
        if base <= 0.02 or (parts["attributes"] == 0 and parts["mood"] == 0 and parts["keywords"] == 0
                            and parts["semantic"] < 0.6):
            continue
        penalty = sum(a.weight for a in avoids if a.value in mine and not a.hard) / avoid_max if avoids else 0.0
        score = base * (1.0 - 0.45 * min(1.0, penalty))
        concept_hits = [c for c in d.concepts if fid in kw and c.lower() in (fam["description"] or "").lower()]
        out.append(Scored(fid, score, parts, sorted(a_hits + m_hits, key=lambda h: -h[1]), concept_hits, facts))
    out.sort(key=lambda s: -s.score)
    if out:
        cutoff = out[0].score * 0.3
        out = [s for s in out if s.score >= cutoff]
    return out


def _base_name(name: str) -> str:
    """'Red Undead Shadow Italic' -> 'red undead': fonts from one family line."""
    words = re.split(r"[\s\-_]+", normalise(name))
    keep = [w for w in words if w not in search._STYLE_WORDS and w not in ("demo", "free", "personal", "use")]
    return " ".join(keep[:2]) if len(keep) >= 2 else (keep[0] if keep else normalise(name))


def diversify(scored: list[Scored], idx: Index, k: int = 60, lam: float = 0.82) -> list[Scored]:
    """Maximal marginal relevance: near-identical families don't crowd the top, but a weak match
    never jumps ahead just for being different."""
    if len(scored) <= 2:
        return scored[:k]
    pool = scored[: k * 3]
    top = pool[0].score or 1.0
    tagsets = {s.fid: {v for vs in idx.tags.get(s.fid, {}).values() for v in vs} for s in pool}
    bases = {s.fid: _base_name(idx.fams[s.fid]["name"]) for s in pool}

    def sim(a: int, b: int) -> float:
        if bases[a] == bases[b]:
            return 1.0
        ta, tb = tagsets[a], tagsets[b]
        return len(ta & tb) / max(len(ta | tb), 1)

    chosen: list[Scored] = [pool[0]]
    per_base: dict[str, int] = {bases[pool[0].fid]: 1}
    rest = pool[1:]
    while rest and len(chosen) < k:
        best, best_v = None, -1e9
        crowded = None
        for s in rest:
            if s.score < 0.5 * chosen[-1].score and best is not None:
                break  # sorted by score: nothing further down may overtake on diversity alone
            if per_base.get(bases[s.fid], 0) >= 2 and len(chosen) < 12:
                crowded = crowded or s   # a third cut of one family waits while good alternatives exist
                continue
            v = lam * (s.score / top) - (1 - lam) * max(sim(s.fid, c.fid) for c in chosen)
            if v > best_v:
                best, best_v = s, v
        if best is None or (crowded is not None and best.score < 0.4 * top):
            best = crowded if crowded is not None else rest[0]
        chosen.append(best)
        rest.remove(best)
        per_base[bases[best.fid]] = per_base.get(bases[best.fid], 0) + 1
    return chosen


# ------------------------------------------------------------------ 6. explanations

_SHOW = {"italic-like": "slanted", "sans-serif": "sans serif", "slab-serif": "slab serif", "3d": "3D"}


def _join(words: list[str]) -> str:
    words = [_SHOW.get(w, w.replace("-", " ")) for w in words]
    if len(words) <= 1:
        return "".join(words)
    return ", ".join(words[:-1]) + " and " + words[-1]


def explain(s: Scored, fam: sqlite3.Row, d: Direction | None = None) -> str:
    """One sentence from the font's real tags and metadata. No AI, no invented visuals."""
    bits: list[str] = []
    tags = [v for v, _ in s.matched[:4]]
    if tags:
        bits.append((f"{d.title}: " if d else "Tagged ") + _join(tags))
    if s.concept_hits:
        bits.append("its description mentions " + _join(s.concept_hits[:2]))
    elif not tags and s.parts.get("keywords"):
        bits.append("its description matches " + (f"the {d.title} brief" if d else "the brief"))
    facts = []
    if "heavy" in s.facts or "bold" in s.facts:
        facts.append(f"goes up to weight {fam['weight_max']}")
    if "thin" in s.facts:
        facts.append(f"goes down to weight {fam['weight_min']}")
    if "italic-like" in s.facts:
        facts.append("has italics")
    if "monospace" in s.facts:
        facts.append("is monospaced")
    if facts:
        bits.append(_join(facts))
    if not bits:
        return ""
    text = "; ".join(bits)
    return text[0].upper() + text[1:] + "."


def _cap_family_lines(rows: list[Result], idx: Index, per_line: int = 2, window: int = 12) -> list[Result]:
    """In the first `window` results, no more than `per_line` cuts of one family (Bodoni Moda 6pt, 12pt...)."""
    head: list[Result] = []
    later: list[Result] = []
    counts: dict[str, int] = {}
    for r in rows:
        base = _base_name(r.name)
        if len(head) < window and counts.get(base, 0) < per_line:
            head.append(r)
            counts[base] = counts.get(base, 0) + 1
        else:
            later.append(r)
    return head + later


# ------------------------------------------------------------------ results for a whole interpretation

def run(con: sqlite3.Connection, interp: Interpretation, cons: Constraints, limit: int = 60,
        semantic: bool = True) -> dict:
    """Rank every direction locally, then blend them into one deduplicated 'All matches' list."""
    idx = build_index(con, cons.filters)
    per: dict[str, list[Scored]] = {}
    for d in interp.directions:
        per[d.id] = diversify(rank_direction(con, idx, d, cons, semantic=semantic), idx, k=limit)
    directions_out = []
    all_rows: list[Result] = []
    for d in interp.directions:
        rows = []
        for s in per[d.id]:
            r = search._result(s.fid, idx.fams[s.fid], s.score, [v for v, _ in s.matched], idx)
            r.why = explain(s, idx.fams[s.fid], d)
            r.directions = [d.id]
            rows.append(r)
            all_rows.append(r)
        directions_out.append(rows)
    # Blend: each family's best normalised score, a small bonus for fitting several directions.
    best: dict[int, tuple[float, Result, list[str]]] = {}
    for d, rows in zip(interp.directions, directions_out):
        top = rows[0].score if rows else 1.0
        for r in rows:
            norm = r.score / top if top else 0.0
            prev = best.get(r.id)
            if prev is None or norm > prev[0]:
                best[r.id] = (norm, r, (prev[2] if prev else []) + [d.id])
            else:
                prev[2].append(d.id)
    blended = []
    titles = {d.id: d.title for d in interp.directions}
    for norm, r, dirs in best.values():
        rr = Result(**{k: v for k, v in r.__dict__.items() if k in Result.__dataclass_fields__})
        rr.score = round(norm + 0.08 * (len(dirs) - 1), 4)
        rr.directions = dirs
        why = r.why
        if len(dirs) > 1:
            why = (why.rstrip(".") + ". " if why else "") + "Also fits " + _join([titles[x] for x in dirs if x != dirs[0]]) + "."
        rr.why = why
        blended.append(rr)
    blended.sort(key=lambda r: (-r.score, r.name.lower()))
    blended = _cap_family_lines(_interleave(blended, interp, limit), idx)
    for rows in directions_out:
        _attach_preview_styles(con, rows)
    _attach_preview_styles(con, blended)
    return {
        "directions": {d.id: [r.as_dict() for r in rows] for d, rows in zip(interp.directions, directions_out)},
        "all": [r.as_dict() for r in blended],
        "library_size": len(idx.fams),
    }


def _interleave(blended: list[Result], interp: Interpretation, limit: int) -> list[Result]:
    """Keep the strongest results first, but don't let one direction fill the whole first screen."""
    out: list[Result] = []
    counts = {d.id: 0 for d in interp.directions}
    rest = list(blended)
    while rest and len(out) < limit:
        window = rest[:6]
        pick = min(window, key=lambda r: (min(counts.get(x, 0) for x in r.directions), -r.score))
        if pick.score < 0.6 * rest[0].score:
            pick = rest[0]
        out.append(pick)
        rest.remove(pick)
        for x in pick.directions:
            counts[x] = counts.get(x, 0) + 1
    return out
