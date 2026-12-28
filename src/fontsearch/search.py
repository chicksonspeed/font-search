"""Rank families for a query. No AI here: vocabulary matches, keyword index, optional local embeddings."""

from __future__ import annotations

import math
import re
import sqlite3
from dataclasses import dataclass, field

from . import db, embed
from .vocab import FACET_WEIGHT, STOPWORDS, analyse, normalise


@dataclass
class Filters:
    variable: bool | None = None
    italic: bool | None = None
    mono: bool | None = None
    swedish: bool | None = None
    script: str | None = None          # "cyrillic", "greek", ...
    min_styles: int | None = None
    min_weight: int | None = None      # family must reach at least this weight (e.g. 800 for black)
    max_weight: int | None = None      # family must go down to at least this weight (e.g. 200 for thin)
    tagged_only: bool = False
    kind: str | None = None            # a classification value: "serif", "script", ...
    favorites: bool = False
    recent: bool = False               # newest families first (only when not searching)
    lowercase: bool | None = None      # family has lowercase letters

    def sql(self) -> tuple[str, list]:
        w, a = [], []
        if self.variable is not None:
            w.append("is_variable = ?"); a.append(int(self.variable))
        if self.italic is not None:
            w.append("has_italic = ?"); a.append(int(self.italic))
        if self.mono is not None:
            w.append("is_mono = ?"); a.append(int(self.mono))
        if self.swedish is not None:
            w.append("swedish = ?"); a.append(int(self.swedish))
        if self.script:
            w.append("(' ' || scripts || ' ') LIKE ?"); a.append(f"% {self.script} %")
        if self.min_styles:
            w.append("style_count >= ?"); a.append(self.min_styles)
        if self.min_weight:
            w.append("weight_max >= ?"); a.append(self.min_weight)
        if self.max_weight:
            w.append("weight_min <= ?"); a.append(self.max_weight)
        if self.lowercase is not None:
            w.append("has_lowercase = ?"); a.append(int(self.lowercase))
        if self.tagged_only:
            w.append("tagged_at IS NOT NULL")
        if self.kind:
            w.append("id IN (SELECT family_id FROM tags WHERE facet = 'classification' AND value = ? AND removed = 0)")
            a.append(self.kind)
        if self.favorites:
            w.append(f"id IN ({FAVORITES_SQL})")
        return (" AND ".join(w) or "1"), a


FAVORITES_SQL = "SELECT family_id FROM tags WHERE facet = 'list' AND value = 'favorite' AND removed = 0"
HIDDEN_FACETS = {"list"}


@dataclass
class Result:
    id: int
    name: str
    score: float
    matched: list[str] = field(default_factory=list)
    tags: dict[str, list[str]] = field(default_factory=dict)
    description: str | None = None
    resembles: str | None = None
    style_count: int = 0
    weight_min: int | None = None
    weight_max: int | None = None
    has_italic: bool = False
    is_variable: bool = False
    tagged: bool = False
    specimen: str | None = None
    preview_style_id: int | None = None
    preview_ps_name: str | None = None
    preview_path: str | None = None
    preview_face_index: int = 0
    favorite: bool = False
    why: str = ""                       # Vibe Search: which direction and tags it matched
    directions: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def parse_full(text: str, keywords: dict[str, list[str]] | None = None, known: set[str] | None = None) -> dict:
    """-> {"values", "excluded", "leftover", "terms"}.

    Exclusions: "-script", "not script", "no serif", "without swashes".
    """
    excluded: list[str] = []

    def neg(m: re.Match) -> str:
        vals = analyse(m.group(1), keywords, known)["values"]
        excluded.extend(vals or [normalise(m.group(1))])
        return " "

    text = re.sub(r"(?:^|\s)-([\w-]+)", neg, text)
    text = re.sub(r"\b(?:not|no|without)\s+([\w-]+)", neg, text, flags=re.I)
    a = analyse(text, keywords, known)
    a["values"] = [v for v in a["values"] if v not in excluded]
    a["leftover"] = [w for w in a["leftover"] if w not in STOPWORDS]
    a["excluded"] = excluded
    return a


def parse(text: str, keywords: dict[str, list[str]] | None = None,
          known: set[str] | None = None) -> tuple[list[str], list[str], list[str]]:
    """-> (wanted vocabulary values, excluded values, leftover keywords)."""
    a = parse_full(text, keywords, known)
    return a["values"], a["excluded"], a["leftover"]


def _fts(con: sqlite3.Connection, words: list[str]) -> dict[int, float]:
    words = [w for w in words if w and w not in STOPWORDS]
    if not words:
        return {}
    terms = " OR ".join('"' + w.replace('"', "") + '"*' for w in words)
    try:
        rows = con.execute(
            "SELECT rowid, bm25(fts, 6.0, 2.0, 1.5, 1.5) AS r FROM fts WHERE fts MATCH ? ORDER BY r LIMIT 300",
            (terms,),
        ).fetchall()
    except sqlite3.OperationalError:
        return {}
    if not rows:
        return {}
    best = rows[0]["r"] or -1.0
    return {r["rowid"]: (r["r"] / best if best else 0.0) for r in rows}  # 1.0 = best match


@dataclass
class Index:
    """Everything ranking needs about the (filtered) library, read once per search."""
    fams: dict[int, sqlite3.Row]
    tags: dict[int, dict[str, list[str]]]
    lookup: dict[int, dict[str, tuple[str, int]]]   # family -> value -> (facet, rank)
    df: dict[str, int]
    known_extra: set[str]                           # free-form tags present in the library
    keywords: dict[str, list[str]]

    @property
    def n(self) -> int:
        return max(len(self.fams), 1)

    def idf(self, v: str) -> float:
        return max(0.15, math.log((self.n + 1) / (self.df.get(v, 0) + 1)))


def build_index(con: sqlite3.Connection, filters: Filters | None = None) -> Index:
    filters = filters or Filters()
    where, args = filters.sql()
    fams = {r["id"]: r for r in con.execute(f"SELECT * FROM families WHERE {where}", args)}
    tag_rows = con.execute(
        "SELECT family_id, facet, value, rank FROM tags WHERE removed = 0 "
        "ORDER BY family_id, facet, source = 'manual' DESC, rank"
    ).fetchall()
    tags: dict[int, dict[str, list[str]]] = {}
    lookup: dict[int, dict[str, tuple[str, int]]] = {}
    known: set[str] = set()
    for r in tag_rows:
        if r["facet"] == "extra":
            known.add(r["value"])
        if r["family_id"] not in fams or r["facet"] in HIDDEN_FACETS:
            continue
        lst = tags.setdefault(r["family_id"], {}).setdefault(r["facet"], [])
        lst.append(r["value"])
        lookup.setdefault(r["family_id"], {}).setdefault(r["value"], (r["facet"], len(lst) - 1))
    df: dict[str, int] = {}
    for vals in lookup.values():
        for v in vals:
            df[v] = df.get(v, 0) + 1
    return Index(fams=fams, tags=tags, lookup=lookup, df=df, known_extra=known, keywords=db.keywords(con))


# Facts the font files themselves prove, used to back up tags that describe them.
def structural(fam: sqlite3.Row, value: str) -> bool | None:
    """True/False when the files can confirm or deny a tag value, None when they can't tell."""
    wmax, wmin = fam["weight_max"] or 400, fam["weight_min"] or 400
    width = fam["width_class"] or 5
    checks = {
        "heavy": wmax >= 700, "bold": wmax >= 700, "fat-face": wmax >= 800, "thin": wmin <= 300,
        "italic-like": bool(fam["has_italic"]), "monospace": bool(fam["is_mono"]),
        "typewriter": bool(fam["is_mono"]) or None, "condensed": width <= 4 or None,
        "extended": width >= 6 or None, "caps-only": (not fam["has_lowercase"]) or None,
        "dingbat": bool(fam["is_symbol"]),
    }
    return checks.get(value)


def _result(fid: int, fam: sqlite3.Row, score: float, matched: list[str], idx: Index) -> Result:
    return Result(
        id=fid, name=fam["name"], score=round(score, 3), matched=matched, tags=idx.tags.get(fid, {}),
        description=fam["description"], resembles=fam["resembles"], style_count=fam["style_count"],
        weight_min=fam["weight_min"], weight_max=fam["weight_max"], has_italic=bool(fam["has_italic"]),
        is_variable=bool(fam["is_variable"]), tagged=fam["tagged_at"] is not None,
        specimen=fam["specimen"],
    )


_STYLE_WORDS = {"regular", "bold", "italic", "light", "thin", "black", "medium", "semibold", "heavy",
                "condensed", "oblique", "book", "roman", "extrabold", "ultralight", "narrow", "display"}


def _names_match(q: str, name: str) -> bool:
    """'helvetica' ~ 'Helvetica Neue'; 'arial bold' ~ 'Arial Unicode MS'; never on style words alone."""
    if not q:
        return False
    if q in name or (len(name) >= 4 and name in q):
        return True
    words = [w for w in re.split(r"[\s\-_]+", q) if w and w not in _STYLE_WORDS]
    if not words or len(words) > 3:
        return False
    nwords = set(re.split(r"[\s\-_]+", name))
    return all(w in nwords for w in words)


def search(con: sqlite3.Connection, text: str = "", facets: dict[str, list[str]] | None = None,
           filters: Filters | None = None, limit: int = 40, semantic: bool = True,
           info: dict | None = None) -> list[Result]:
    """Literal search. Pass a dict as `info` to get back what the query was understood as."""
    filters = filters or Filters()
    idx = build_index(con, filters)
    a = parse_full(text or "", idx.keywords, idx.known_extra)
    wanted, excluded, leftover = a["values"], a["excluded"], a["leftover"]
    # How much each requested value matters: words typed count fully; for an image, the
    # values listed first in each facet are the ones the model was surest about.
    qweight: dict[str, float] = {v: 1.0 for v in wanted}
    for vals in (facets or {}).values():
        for i, v in enumerate(vals):
            v = normalise(v)
            if v and v not in excluded:
                qweight[v] = max(qweight.get(v, 0.0), 1.0 / (1 + 0.25 * i))
                if v not in wanted:
                    wanted.append(v)
    if info is not None:
        info.update({"values": list(wanted), "excluded": excluded, "leftover": leftover, "terms": a["terms"]})
    if not idx.fams:
        return []

    kw = _fts(con, leftover + [t for t in a["terms"] if " " not in t])
    sims: dict[int, float] = {}
    if semantic and text.strip() and embed.available():
        raw = embed.similarities(con, text)
        if raw:
            lo, hi = min(raw.values()), max(raw.values())
            sims = {k: (v - lo) / (hi - lo) if hi > lo else 0.0 for k, v in raw.items()}

    results: list[Result] = []
    browsing = not wanted and not leftover and not text.strip()
    q_n = normalise(text or "")
    for fid, fam in idx.fams.items():
        mine = idx.lookup.get(fid, {})
        if any(v in mine for v in excluded):
            continue
        score, matched = 0.0, []
        for v in wanted:
            if v in mine:
                facet, rank = mine[v]
                score += FACET_WEIGHT.get(facet, 1.0) / (1 + 0.35 * rank) * idx.idf(v) * qweight.get(v, 1.0)
                matched.append(v)
            if structural(fam, v):
                score += 0.6 * qweight.get(v, 1.0)
        if fid in kw:
            score += 2.5 * kw[fid]
        if fid in sims:
            score += 2.0 * sims[fid] ** 2
        named = _names_match(q_n, normalise(fam["name"]))
        if named:
            score += 6.0
        if not browsing and score <= 0:
            continue
        if not browsing and not matched and fid not in kw and fid not in sims and not named:
            continue  # only metadata agreed (e.g. "has a bold"): not a match on its own
        results.append(_result(fid, fam, score, matched, idx))
    if browsing:
        if filters.recent:
            results.sort(key=lambda r: -r.id)
        else:
            results.sort(key=lambda r: r.name.lower())
    else:
        results.sort(key=lambda r: (-r.score, r.name.lower()))
        if results and (facets or len(wanted) >= 3):
            # Many requested values: keep fonts reasonably close to the best match instead
            # of every font that shares one common tag. Pictures name many values, so they
            # get the stricter cut.
            cutoff = results[0].score * (0.45 if facets else 0.2)
            results = [r for r in results if r.score >= cutoff]
    if info is not None:
        info["unknown"] = [w for w in leftover if not _fts(con, [w])]
    results = results[:limit]
    _attach_preview_styles(con, results)
    return results


def _attach_preview_styles(con: sqlite3.Connection, results: list[Result]) -> None:
    favs = {r[0] for r in con.execute(FAVORITES_SQL)}
    for r in results:
        r.favorite = r.id in favs
        styles = con.execute(
            "SELECT id, italic, weight, ps_name, path, face_index FROM styles WHERE family_id = ?", (r.id,)
        ).fetchall()
        if styles:
            s = min(styles, key=lambda s: (s["italic"], abs((s["weight"] or 400) - 400)))
            r.preview_style_id, r.preview_ps_name = s["id"], s["ps_name"]
            r.preview_path, r.preview_face_index = s["path"], s["face_index"]


def library(con: sqlite3.Connection) -> dict:
    """Counts for the Mac app's sidebar."""
    from .vocab import FACETS
    q = lambda sql, *a: con.execute(sql, a).fetchone()[0]
    counts = dict(con.execute(
        "SELECT value, COUNT(DISTINCT family_id) FROM tags WHERE facet = 'classification' AND removed = 0 GROUP BY value"
    ).fetchall())
    return {
        "total": q("SELECT COUNT(*) FROM families"),
        "tagged": q("SELECT COUNT(*) FROM families WHERE tagged_at IS NOT NULL"),
        "favorites": q(f"SELECT COUNT(*) FROM families WHERE id IN ({FAVORITES_SQL})"),
        "kinds": [{"name": k, "count": counts[k]} for k in FACETS["classification"] if counts.get(k)],
    }


def family_detail(con: sqlite3.Connection, fam_id: int) -> dict | None:
    fam = con.execute("SELECT * FROM families WHERE id = ?", (fam_id,)).fetchone()
    if fam is None:
        return None
    styles = [dict(s) for s in con.execute(
        "SELECT id, path, face_index, ps_name, full_name, style_name, weight, width_class, italic, is_variable "
        "FROM styles WHERE family_id = ? ORDER BY italic, weight", (fam_id,))]
    manual = {(r["facet"], r["value"]): bool(r["removed"]) for r in con.execute(
        "SELECT facet, value, removed FROM tags WHERE family_id = ? AND source = 'manual'", (fam_id,))}
    d = dict(fam)
    d["tags"] = {f: v for f, v in db.active_tags(con, fam_id).items() if f not in HIDDEN_FACETS}
    d["favorite"] = con.execute(f"SELECT 1 FROM ({FAVORITES_SQL}) WHERE family_id = ?", (fam_id,)).fetchone() is not None
    d["manual"] = [f"{f}:{v}" for (f, v), removed in manual.items() if not removed]
    d["styles"] = styles
    return d


def edit_tags(con: sqlite3.Connection, fam_id: int, add: list[tuple[str, str]] = (),
              remove: list[tuple[str, str]] = ()) -> None:
    """Manual edits always win over AI tags, including after a re-tag."""
    for facet, value in add:
        value = normalise(value)
        con.execute(
            """INSERT INTO tags(family_id, facet, value, rank, source, removed) VALUES (?, ?, ?, 0, 'manual', 0)
               ON CONFLICT(family_id, facet, value) DO UPDATE SET source = 'manual', removed = 0, rank = 0""",
            (fam_id, facet, value),
        )
    for facet, value in remove:
        value = normalise(value)
        con.execute(
            """INSERT INTO tags(family_id, facet, value, rank, source, removed) VALUES (?, ?, ?, 99, 'manual', 1)
               ON CONFLICT(family_id, facet, value) DO UPDATE SET source = 'manual', removed = 1""",
            (fam_id, facet, value),
        )
    con.execute("DELETE FROM embeddings WHERE family_id = ?", (fam_id,))
    db.refresh_fts(con, fam_id)
    con.commit()
