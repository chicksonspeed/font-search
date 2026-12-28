"""Validated shapes for Vibe Search.

Claude's answer is untrusted input. Nothing from it reaches SQL, commands or settings:
`validate()` turns it into these models, maps every attribute onto the controlled
vocabulary (or a free-form tag the library really has), and keeps the rest as plain
search phrases.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

from .vocab import ALL_VALUES, analyse, normalise

MAX_TEXT = 600


def _clip(s: object, n: int = MAX_TEXT) -> str:
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s[:n]


class Attribute(BaseModel):
    value: str                       # a vocabulary value, or a free-form tag the library has
    weight: float = Field(1.0, ge=0.0, le=1.0)
    kind: Literal["want", "avoid"] = "want"
    locked: bool = False
    source: Literal["ai", "user"] = "ai"
    hard: bool = False               # an explicit exclusion the user typed ("no script")

    @property
    def facet(self) -> str:
        return ALL_VALUES.get(self.value, "extra")


class Direction(BaseModel):
    id: str
    title: str
    description: str = ""
    visual_reference: str = ""
    semantic_query: str = ""
    attributes: list[Attribute] = Field(default_factory=list)
    concepts: list[str] = Field(default_factory=list)   # ideas the vocabulary can't hold, kept for text search

    def wants(self) -> list[Attribute]:
        return [a for a in self.attributes if a.kind == "want" and a.weight > 0]

    def avoids(self) -> list[Attribute]:
        return [a for a in self.attributes if a.kind == "avoid" and a.weight > 0]


class Interpretation(BaseModel):
    intent: Literal["conceptual", "literal", "mixed"] = "conceptual"
    original_query: str
    vibe_prompt: str
    summary: str = ""
    visual_references: list[str] = Field(default_factory=list)
    mood: list[str] = Field(default_factory=list)
    explicit_constraints: list[str] = Field(default_factory=list)
    directions: list[Direction]

    @field_validator("directions")
    @classmethod
    def _some(cls, v):
        if not v:
            raise ValueError("no usable creative directions")
        return v


class InvalidInterpretation(ValueError):
    pass


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40] or "direction"


def to_values(term: str, known: set[str], keywords: dict[str, list[str]] | None = None) -> list[str]:
    """Map one free word or phrase onto tag values: vocabulary, synonyms, user keywords, library tags."""
    t = normalise(term).replace("_", " ")
    if not t:
        return []
    if t in ALL_VALUES:
        return [t]
    if t.replace(" ", "-") in ALL_VALUES:
        return [t.replace(" ", "-")]
    if t in known or t.replace("-", " ") in known:
        return [t if t in known else t.replace("-", " ")]
    a = analyse(t, keywords, known)
    if a["values"] and not a["leftover"]:
        return a["values"]
    return []


def _weight(x) -> float:
    try:
        w = float(x)
    except (TypeError, ValueError):
        return 0.7
    if w != w:  # NaN
        return 0.7
    return min(1.0, max(0.0, w))


def clean_attributes(raw: list, kind: str, known: set[str], keywords=None,
                     concepts: list[str] | None = None) -> list[Attribute]:
    """Weighted values -> vocabulary attributes. Unknown terms go to `concepts`, not lost."""
    out: dict[str, Attribute] = {}
    for item in raw or []:
        if isinstance(item, str):
            term, w = item, 0.7
        elif isinstance(item, dict):
            term, w = item.get("value", ""), _weight(item.get("weight", 0.7))
        else:
            continue
        vals = to_values(str(term), known, keywords)
        if not vals:
            t = _clip(term, 60)
            if t and concepts is not None and kind == "want" and t not in concepts:
                concepts.append(t)
            continue
        for i, v in enumerate(vals):
            vw = w if i == 0 else round(w * 0.8, 3)  # a synonym's later values matter a bit less
            if v in out:
                out[v].weight = max(out[v].weight, vw)
            else:
                out[v] = Attribute(value=v, weight=vw, kind=kind)
    return list(out.values())


def validate(raw: dict, query: str, known: set[str], keywords=None, max_directions: int = 3) -> tuple[Interpretation, list[str]]:
    """Untrusted model output -> Interpretation. Raises InvalidInterpretation when nothing usable remains."""
    warnings: list[str] = []
    if not isinstance(raw, dict):
        raise InvalidInterpretation("The answer wasn't a structured interpretation.")
    dirs: list[Direction] = []
    seen_ids: set[str] = set()
    seen_sets: list[frozenset] = []
    for d in (raw.get("directions") or [])[: max_directions + 2]:
        if not isinstance(d, dict):
            continue
        title = _clip(d.get("title"), 60)
        if not title:
            warnings.append("Dropped a direction without a title.")
            continue
        concepts: list[str] = [c for c in (_clip(x, 60) for x in (d.get("concepts") or []) if isinstance(x, str)) if c]
        wants = clean_attributes(d.get("attributes") or [], "want", known, keywords, concepts)
        avoids = clean_attributes(d.get("avoid") or [], "avoid", known, keywords)
        want_vals = {a.value for a in wants}
        avoids = [a for a in avoids if a.value not in want_vals]  # wanting and avoiding the same thing: keep want
        if not wants:
            # Free phrases alone can't rank a library reliably: a direction needs real tags.
            warnings.append(f"Dropped '{title}': none of its attributes fit the vocabulary.")
            continue
        sig = frozenset(want_vals)
        if any(sig and len(sig & s) / max(len(sig | s), 1) > 0.85 for s in seen_sets):
            warnings.append(f"Dropped '{title}': almost the same as another direction.")
            continue
        did = _slug(d.get("id") or title)
        while did in seen_ids:
            did += "-2"
        seen_ids.add(did)
        seen_sets.append(sig)
        dirs.append(Direction(
            id=did, title=title, description=_clip(d.get("description"), 300),
            visual_reference=_clip(d.get("visual_reference"), 200),
            semantic_query=_clip(d.get("semantic_query") or d.get("description") or title, 200),
            attributes=sorted(wants, key=lambda a: -a.weight) + avoids, concepts=concepts[:8],
        ))
        if len(dirs) == max_directions:
            break
    if not dirs:
        raise InvalidInterpretation("None of the creative directions could be used.")
    prompt = _clip(raw.get("vibe_prompt"), 900)
    if not prompt:
        raise InvalidInterpretation("The answer had no creative brief.")
    intent = raw.get("intent") if raw.get("intent") in ("conceptual", "literal", "mixed") else "conceptual"
    try:
        interp = Interpretation(
            intent=intent, original_query=_clip(query, 300), vibe_prompt=prompt,
            summary=_clip(raw.get("summary"), 200),
            visual_references=[_clip(x, 80) for x in (raw.get("visual_references") or [])[:8] if isinstance(x, str) and x.strip()],
            mood=[_clip(x, 40) for x in (raw.get("mood") or [])[:8] if isinstance(x, str) and x.strip()],
            explicit_constraints=[_clip(x, 120) for x in (raw.get("explicit_constraints") or [])[:8]
                                  if isinstance(x, str) and x.strip()],
            directions=dirs,
        )
    except ValidationError as e:  # pragma: no cover - the code above already enforces this
        raise InvalidInterpretation(str(e)) from e
    return interp, warnings
