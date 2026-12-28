"""Vibe Search sessions: the current interpretation, the user's edits, refinements, undo/redo.

Sessions live in memory (the engine runs for as long as the app does). They're written to
the vibe_history table only when the user keeps search history on. Interpretations are
cached separately from results: results are always re-ranked against the current library.
"""

from __future__ import annotations

import copy
import hashlib
import json
import sqlite3
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field

from . import db
from .vibe_models import Attribute, Direction, Interpretation, to_values
from .vibe_prompt import PROMPT_VERSION
from .vocab import normalise, vocab_version

# ------------------------------------------------------------------ settings

DEFAULTS = {
    "vibe_enabled": True,     # Vibe Search available at all
    "vibe_consent": False,    # the user accepted that search text goes to Anthropic
    "vibe_cache": True,       # reuse interpretations of identical searches
    "vibe_history": False,    # keep recent Vibe searches on disk
}

PRIVACY_NOTICE = ("Vibe Search uses Claude to interpret your description. Your search text is sent to "
                  "Anthropic. Your font library and font files stay on your Mac.")


def settings(con: sqlite3.Connection) -> dict:
    return {k: db.get_setting(con, k, v) for k, v in DEFAULTS.items()}


def update_settings(con: sqlite3.Connection, changes: dict) -> dict:
    for k, v in changes.items():
        if k in DEFAULTS and isinstance(v, bool):
            db.set_setting(con, k, v)
            if k == "vibe_history" and not v:
                con.execute("DELETE FROM vibe_history")
                con.commit()
    return settings(con)


# ------------------------------------------------------------------ cache

def cache_key(query: str, context: dict | None, model: str, opts: dict | None = None) -> str:
    blob = json.dumps({
        "q": normalise(query), "ctx": context, "model": model, "prompt": PROMPT_VERSION,
        "vocab": vocab_version(), "opts": opts or {"directions": 3},
    }, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()


def cache_get(con: sqlite3.Connection, key: str) -> dict | None:
    r = con.execute("SELECT payload FROM vibe_cache WHERE key = ?", (key,)).fetchone()
    return json.loads(r[0]) if r else None


def cache_put(con: sqlite3.Connection, key: str, query: str, payload: dict) -> None:
    con.execute("INSERT OR REPLACE INTO vibe_cache(key, query, payload) VALUES (?, ?, ?)",
                (key, query[:300], json.dumps(payload, ensure_ascii=False)))
    con.execute("DELETE FROM vibe_cache WHERE key NOT IN (SELECT key FROM vibe_cache ORDER BY created_at DESC LIMIT 500)")
    con.commit()


def cache_clear(con: sqlite3.Connection) -> int:
    n = con.execute("SELECT COUNT(*) FROM vibe_cache").fetchone()[0]
    con.execute("DELETE FROM vibe_cache")
    con.commit()
    return n


# ------------------------------------------------------------------ sessions

@dataclass
class Snapshot:
    interp: dict                 # Interpretation.model_dump()
    label: str                   # what produced it: "search", "refine", "edit", "reset"
    refinements: list[str] = field(default_factory=list)   # instructions that led here, oldest first


@dataclass
class Session:
    id: str
    query: str
    filters: dict
    base: Snapshot                                   # the first interpretation, for Reset
    current: Snapshot
    undo: list[Snapshot] = field(default_factory=list)
    redo: list[Snapshot] = field(default_factory=list)
    removed: dict[str, set[str]] = field(default_factory=dict)   # direction id -> values the user removed
    warnings: list[str] = field(default_factory=list)
    cached: bool = False
    version: int = 1
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @property
    def interp(self) -> Interpretation:
        return Interpretation.model_validate(self.current.interp)

    @property
    def refinements(self) -> list[str]:
        return self.current.refinements

    def push(self, interp: Interpretation, label: str, instruction: str | None = None) -> None:
        self.undo.append(self.current)
        del self.undo[:-30]
        self.redo.clear()
        refs = list(self.current.refinements) + ([instruction] if instruction else [])
        self.current = Snapshot(interp.model_dump(), label, refs[-12:])
        self.version += 1

    def do_undo(self) -> bool:
        if not self.undo:
            return False
        self.redo.append(self.current)
        self.current = self.undo.pop()
        self.version += 1
        return True

    def do_redo(self) -> bool:
        if not self.redo:
            return False
        self.undo.append(self.current)
        self.current = self.redo.pop()
        self.version += 1
        return True

    def reset(self) -> None:
        self.undo.append(self.current)
        self.redo.clear()
        self.current = copy.deepcopy(self.base)
        self.version += 1
        self.removed.clear()

    def locked(self) -> list[str]:
        return sorted({a.value for d in self.interp.directions for a in d.attributes if a.locked})


class Store:
    def __init__(self, size: int = 40):
        self._s: OrderedDict[str, Session] = OrderedDict()
        self._lock = threading.Lock()
        self.size = size

    def new(self, query: str, filters: dict, interp: Interpretation, warnings: list[str], cached: bool) -> Session:
        snap = Snapshot(interp.model_dump(), "search")
        s = Session(id=uuid.uuid4().hex[:16], query=query, filters=filters, base=snap,
                    current=copy.deepcopy(snap), warnings=warnings, cached=cached)
        with self._lock:
            self._s[s.id] = s
            while len(self._s) > self.size:
                self._s.popitem(last=False)
        return s

    def get(self, sid: str) -> Session | None:
        with self._lock:
            s = self._s.get(sid)
            if s:
                self._s.move_to_end(sid)
            return s


STORE = Store()


def remember(con: sqlite3.Connection, s: Session) -> None:
    """Keep the search on disk only if the user wants history."""
    if not settings(con)["vibe_history"]:
        return
    con.execute("INSERT INTO vibe_history(query, session) VALUES (?, ?)",
                (s.query[:300], json.dumps({"interp": s.current.interp, "refinements": s.refinements})))
    con.execute("DELETE FROM vibe_history WHERE id NOT IN (SELECT id FROM vibe_history ORDER BY id DESC LIMIT 100)")
    con.commit()


# ------------------------------------------------------------------ local edits (no AI)

def apply_ops(s: Session, ops: list[dict], known: set[str], keywords=None) -> list[str]:
    """Structured edits: weights, add, remove, avoid/want, lock. Returns problems, if any."""
    interp = s.interp
    problems: list[str] = []
    dmap = {d.id: d for d in interp.directions}
    for op in ops:
        kind = op.get("op")
        target = op.get("direction") or "all"
        targets = list(dmap.values()) if target == "all" else ([dmap[target]] if target in dmap else [])
        if not targets:
            problems.append(f"No direction '{target}'.")
            continue
        raw_value = str(op.get("value", ""))[:60]
        if kind == "add":
            vals = to_values(raw_value, known, keywords)
            w = _w(op.get("weight", 0.8))
            for d in targets:
                if not vals:
                    if raw_value.strip() and raw_value.strip().lower() not in d.concepts:
                        d.concepts.append(raw_value.strip().lower())  # still searched in descriptions
                    continue
                for v in vals:
                    a = _find(d, v)
                    if a:
                        a.weight, a.kind, a.source = w, "want", "user"
                    else:
                        d.attributes.append(Attribute(value=v, weight=w, source="user"))
                    s.removed.get(d.id, set()).discard(v)
            continue
        value = normalise(raw_value)
        for d in targets:
            a = _find(d, value)
            if kind == "remove":
                if a:
                    d.attributes.remove(a)
                elif value in d.concepts:
                    d.concepts.remove(value)
                s.removed.setdefault(d.id, set()).add(value)
            elif a is None:
                if target != "all":
                    problems.append(f"'{value}' isn't in {d.title}.")
            elif kind == "weight":
                a.weight = _w(op.get("weight", a.weight))
            elif kind == "avoid":
                a.kind = "avoid"
            elif kind == "want":
                a.kind = "want"
            elif kind == "lock":
                a.locked = bool(op.get("locked", True))
            else:
                problems.append(f"Unknown edit '{kind}'.")
    for d in interp.directions:
        d.attributes.sort(key=lambda a: (a.kind != "want", -a.weight))
    s.push(interp, "edit")
    return problems


def _w(x) -> float:
    try:
        return min(1.0, max(0.0, float(x)))
    except (TypeError, ValueError):
        return 0.8


def _find(d: Direction, value: str) -> Attribute | None:
    return next((a for a in d.attributes if a.value == value), None)


def merge_refinement(s: Session, new: Interpretation, focus: str | None) -> Interpretation:
    """Keep what the user decided by hand: locked and user-added attributes, and removals."""
    old = s.interp
    old_by_id = {d.id: d for d in old.directions}
    old_by_title = {d.title.lower(): d for d in old.directions}
    out_dirs = []
    for i, d in enumerate(new.directions):
        prev = old_by_id.get(d.id) or old_by_title.get(d.title.lower()) or (
            old.directions[i] if focus is None and i < len(old.directions) else None)
        if focus and prev is not None and prev.id != focus and focus in old_by_id:
            out_dirs.append(prev)          # untouched directions stay exactly as they were
            continue
        if prev is not None:
            removed = s.removed.get(prev.id, set())
            keep = [a for a in prev.attributes if a.locked or a.source == "user"]
            d.attributes = [a for a in d.attributes if a.value not in removed and not any(k.value == a.value for k in keep)]
            d.attributes = keep + d.attributes
            d.id = prev.id if prev.id not in {x.id for x in out_dirs} else d.id
            if removed:
                s.removed.setdefault(d.id, set()).update(removed)
        out_dirs.append(d)
    new.directions = out_dirs
    return new


def summary(s: Session) -> dict:
    interp = s.interp
    return {
        "id": s.id, "version": s.version, "query": s.query, "cached": s.cached,
        "interpretation": {k: v for k, v in interp.model_dump().items() if k != "directions"},
        "directions": [d.model_dump() for d in interp.directions],
        "can_undo": bool(s.undo), "can_redo": bool(s.redo),
        "refinements": list(s.refinements[-10:]), "warnings": s.warnings[-6:],
        "edited": s.current.label != "search",
    }


def now() -> float:
    return time.monotonic()


# ------------------------------------------------------------------ service: what the API calls

def _context(s: Session, instruction: str, focus: str | None, combine: list[str] | None) -> dict:
    return {"base": s.current.interp, "instruction": normalise(instruction), "focus": focus,
            "combine": combine, "history": s.refinements[-4:]}


def _extra_tags(idx) -> list[str]:
    """Library free-form tags worth offering to the model: the most common ones, never font names."""
    counts: dict[str, int] = {}
    for vals in idx.lookup.values():
        for v, (facet, _) in vals.items():
            if facet == "extra":
                counts[v] = counts.get(v, 0) + 1
    return [v for v, n in sorted(counts.items(), key=lambda x: -x[1]) if n >= 3][:120]


def start(cfg, con: sqlite3.Connection, query: str, filters, regenerate: bool = False,
          avoid_titles: list[str] | None = None, client=None) -> Session:
    """New search: one AI request (or a cache hit), validated, into a fresh session."""
    from . import vibe
    from .search import build_index
    from .vibe_prompt import first_message
    idx = build_index(con)
    use_cache = settings(con)["vibe_cache"] and not regenerate
    key = cache_key(query, None, cfg.vibe_model)
    raw = cache_get(con, key) if use_cache else None
    cached = raw is not None
    if raw is None:
        raw = vibe.call_model(cfg.vibe_model, first_message(query, _extra_tags(idx), avoid_titles), con, client)
    interp, warnings = vibe.interpret(raw, query, idx)
    if settings(con)["vibe_cache"]:
        cache_put(con, key, query, raw)
    s = STORE.new(query, filters.__dict__.copy(), interp, warnings, cached)
    remember(con, s)
    return s


def refine(cfg, con: sqlite3.Connection, s: Session, instruction: str, focus: str | None = None,
           combine: list[str] | None = None, brief: str | None = None, client=None) -> Session:
    from . import vibe
    from .search import build_index
    from .vibe_prompt import refine_message
    idx = build_index(con)
    current = s.interp
    if brief is not None and brief.strip() and brief.strip() != current.vibe_prompt:
        current.vibe_prompt = brief.strip()[:900]
        instruction = instruction or "I rewrote the brief. Rebuild the directions from the brief as it is now."
    instruction = (instruction or "").strip()
    if not instruction:
        raise vibe.VibeError("empty", "Type how you'd like to change the search.")
    compact = {k: v for k, v in current.model_dump().items() if k in ("vibe_prompt", "summary", "directions")}
    for d in compact["directions"]:
        d["attributes"] = [{"value": a["value"], "weight": a["weight"], "kind": a["kind"]} for a in d["attributes"]]
    ctx = _context(s, instruction, focus, combine) | {"brief": current.vibe_prompt}
    key = cache_key(s.query, ctx, cfg.vibe_model)
    raw = cache_get(con, key) if settings(con)["vibe_cache"] else None
    if raw is None:
        msg = refine_message(s.query, compact, instruction, s.refinements, focus, combine, s.locked(), _extra_tags(idx))
        raw = vibe.call_model(cfg.vibe_model, msg, con, client)
    new, warnings = vibe.interpret(raw, s.query, idx)
    if brief is not None and brief.strip():
        new.vibe_prompt = brief.strip()[:900]
    new = merge_refinement(s, new, focus)
    if settings(con)["vibe_cache"]:
        cache_put(con, key, s.query, raw)
    with s.lock:
        s.push(new, "refine", instruction)
        s.warnings = warnings
    remember(con, s)
    return s


def regenerate(cfg, con: sqlite3.Connection, s: Session, client=None) -> Session:
    """Fresh directions for the same search, always bypassing the cache."""
    from . import vibe
    from .search import build_index
    from .vibe_prompt import first_message
    idx = build_index(con)
    titles = [d.title for d in s.interp.directions]
    raw = vibe.call_model(cfg.vibe_model, first_message(s.query, _extra_tags(idx), titles), con, client)
    new, warnings = vibe.interpret(raw, s.query, idx)
    new = merge_refinement(s, new, None)
    with s.lock:
        s.push(new, "regenerate", None)
        s.warnings = warnings
    return s


def results(con: sqlite3.Connection, s: Session, limit: int = 60) -> dict:
    """Session + locally ranked results. Re-run after every edit; no AI involved."""
    from . import vibe
    from .search import Filters, build_index
    interp = s.interp
    base = Filters(**s.filters)
    idx = build_index(con)
    cons = vibe.parse_constraints(s.query, base, interp.explicit_constraints + s.refinements,
                                  idx.keywords, idx.known_extra)
    ranked = vibe.run(con, interp, cons, limit=limit)
    out = summary(s)
    out["constraints"] = cons.as_dict()
    out["results"] = ranked["all"]
    for d in out["directions"]:
        d["results"] = ranked["directions"].get(d["id"], [])
    out["library_size"] = ranked["library_size"]
    if not ranked["all"]:
        out["empty_reason"] = _empty_reason(con, cons, ranked["library_size"])
    return out


def _empty_reason(con: sqlite3.Connection, cons, library_size: int) -> str:
    total = con.execute("SELECT COUNT(*) FROM families").fetchone()[0]
    if total == 0:
        return "Your font library is empty. Add a font folder in Settings."
    if library_size == 0 and cons.applied:
        return ("No font meets: " + "; ".join(cons.applied) +
                ". Remove that requirement from the search to see close matches.")
    if cons.applied:
        return ("Nothing fits all three directions with: " + "; ".join(cons.applied) +
                ". Try relaxing a requirement or refining the search.")
    return "No fonts in your library match these directions. Try Regenerate or refine the search."
