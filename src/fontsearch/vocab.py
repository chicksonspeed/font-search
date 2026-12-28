"""The controlled tag vocabulary, plus query synonyms that map everyday words onto it.

Facets are what the vision model fills in. Keeping the values fixed makes tags
consistent across the whole library and lets text search work without any AI.
"""

from __future__ import annotations

import re

FACETS: dict[str, list[str]] = {
    "classification": [
        "serif", "sans-serif", "slab-serif", "script", "handwritten", "display",
        "monospace", "blackletter", "decorative", "pixel", "stencil", "dingbat",
    ],
    "subclass": [
        "geometric", "grotesque", "neo-grotesque", "humanist", "didone", "transitional",
        "old-style", "glyphic", "brush", "calligraphic", "formal-script", "casual-script",
        "typewriter", "rounded", "wide", "fat-face", "western", "tuscan", "techno",
        "graffiti", "comic", "marker", "chalk", "inline", "outline",
    ],
    "mood": [
        "elegant", "playful", "friendly", "aggressive", "spooky", "romantic", "luxurious",
        "technical", "minimal", "grungy", "cute", "serious", "calm", "rebellious", "bold",
        "whimsical", "nostalgic", "mysterious", "energetic", "warm", "cold", "classic",
        "quirky", "dramatic", "sophisticated", "rustic", "industrial", "dreamy", "sporty",
    ],
    "era": [
        "medieval", "victorian", "art-nouveau", "art-deco", "1930s", "1940s", "1950s",
        "1960s", "1970s", "1980s", "1990s", "y2k", "contemporary", "futuristic", "timeless",
    ],
    "genre": [
        "wedding", "horror", "halloween", "sci-fi", "fantasy", "hip-hop", "metal", "punk",
        "rock", "kids", "editorial", "branding", "packaging", "signage", "ui", "gaming",
        "holiday", "christmas", "sports", "fashion", "food", "coffee-shop", "tattoo",
        "western", "military", "nautical", "tropical", "rave", "corporate", "academic",
        "comic-book", "poster", "logo", "headline", "body-text", "invitation", "retro-diner",
    ],
    "features": [
        "condensed", "extended", "rounded", "high-contrast", "low-contrast", "monoline",
        "caps-only", "distressed", "textured", "outline", "inline", "shadow", "3d",
        "swashes", "ligatures", "dripping", "glitch", "hand-drawn", "brushy", "stencil-cuts",
        "small-x-height", "large-x-height", "thin", "heavy", "italic-like", "irregular",
        "geometric-shapes", "ornamental",
    ],
}

# Facets that carry the most search weight when matched.
FACET_WEIGHT = {
    "classification": 3.0,
    "subclass": 2.0,
    "mood": 2.5,
    "era": 2.5,
    "genre": 2.0,
    "features": 2.0,
    "extra": 1.5,
}

# Everyday words -> vocabulary values. Keys are matched as whole words or phrases.
SYNONYMS: dict[str, list[str]] = {
    "sans": ["sans-serif"], "sans serif": ["sans-serif"], "slab": ["slab-serif"],
    "cursive": ["script"], "handwriting": ["handwritten"], "hand written": ["handwritten"],
    "calligraphy": ["calligraphic"], "mono": ["monospace"], "code": ["monospace"],
    "coding": ["monospace"], "gothic": ["blackletter", "medieval"], "old english": ["blackletter"],
    "fraktur": ["blackletter"], "8-bit": ["pixel"], "8 bit": ["pixel"], "bitmap": ["pixel"],
    "retro game": ["pixel", "gaming"], "video game": ["gaming"], "arcade": ["pixel", "gaming", "1980s"],
    "creepy": ["spooky", "horror"], "scary": ["spooky", "horror"], "haunted": ["spooky", "halloween"],
    "zombie": ["horror", "dripping"], "blood": ["horror", "dripping"], "evil": ["spooky", "metal"],
    "fancy": ["elegant", "luxurious"], "classy": ["elegant", "sophisticated"], "posh": ["luxurious"],
    "luxury": ["luxurious"], "premium": ["luxurious", "sophisticated"], "chic": ["fashion", "elegant"],
    "fun": ["playful"], "funny": ["playful", "comic"], "silly": ["playful", "quirky"],
    "kawaii": ["cute"], "childish": ["kids", "playful"], "children": ["kids"], "childrens": ["kids"],
    "kid": ["kids"], "baby": ["kids", "cute"], "girly": ["cute", "romantic"], "love": ["romantic"],
    "valentine": ["romantic"], "valentines": ["romantic"], "marriage": ["wedding"],
    "angry": ["aggressive"], "tough": ["aggressive", "bold"], "edgy": ["rebellious"],
    "dirty": ["grungy", "distressed"], "grunge": ["grungy", "1990s"], "worn": ["distressed"],
    "vintage": ["nostalgic"], "retro": ["nostalgic"], "old school": ["nostalgic"], "oldschool": ["nostalgic"],
    "old": ["classic"], "modern": ["contemporary"], "clean": ["minimal"], "simple": ["minimal"],
    "tech": ["technical", "futuristic"], "techy": ["technical"], "robot": ["sci-fi", "techno"],
    "space": ["sci-fi", "futuristic"], "cyberpunk": ["futuristic", "sci-fi", "glitch"],
    "neon": ["1980s", "rave"], "synthwave": ["1980s", "futuristic"], "vaporwave": ["1990s", "y2k"],
    "disco": ["1970s"], "groovy": ["1970s", "1960s"], "hippie": ["1960s", "1970s"],
    "psychedelic": ["1960s"], "deco": ["art-deco"], "art deco": ["art-deco"], "gatsby": ["art-deco", "1930s"],
    "nouveau": ["art-nouveau"], "art nouveau": ["art-nouveau"], "noir": ["1940s", "mysterious"],
    "pinup": ["1950s"], "pin-up": ["1950s"], "diner": ["retro-diner", "1950s"],
    "eighties": ["1980s"], "80s": ["1980s"], "nineties": ["1990s"], "90s": ["1990s"],
    "seventies": ["1970s"], "70s": ["1970s"], "sixties": ["1960s"], "60s": ["1960s"],
    "fifties": ["1950s"], "50s": ["1950s"], "forties": ["1940s"], "40s": ["1940s"],
    "thirties": ["1930s"], "30s": ["1930s"], "2000s": ["y2k"], "rap": ["hip-hop"],
    "hiphop": ["hip-hop"], "heavy metal": ["metal"], "band": ["rock", "metal"],
    "xmas": ["christmas", "holiday"], "festive": ["holiday"], "magazine": ["editorial"],
    "newspaper": ["editorial", "serif"], "book": ["body-text", "editorial"], "reading": ["body-text"],
    "text": ["body-text"], "app": ["ui"], "interface": ["ui"], "website": ["ui"],
    "logo": ["logo", "branding"], "brand": ["branding"], "title": ["headline", "display"],
    "headline": ["headline"], "heading": ["headline"], "poster": ["poster", "display"],
    "cafe": ["coffee-shop"], "coffee": ["coffee-shop"], "restaurant": ["food"], "menu": ["food"],
    "army": ["military", "stencil"], "sea": ["nautical"], "beach": ["tropical"], "summer": ["tropical"],
    "cowboy": ["western"], "wild west": ["western"], "circus": ["western", "decorative"],
    "techno": ["techno", "rave"], "club": ["rave"], "party": ["rave", "playful"],
    "thin": ["thin"], "light": ["thin"], "fat": ["heavy", "fat-face"], "chunky": ["heavy"],
    "thick": ["heavy"], "narrow": ["condensed"], "tall": ["condensed"], "wide": ["extended"],
    "round": ["rounded"], "bubbly": ["rounded", "playful"], "soft": ["rounded", "warm"],
    "drippy": ["dripping"], "glitchy": ["glitch"], "sketchy": ["hand-drawn"], "brush": ["brush", "brushy"],
    "graffiti": ["graffiti"], "street": ["graffiti", "hip-hop"], "comic": ["comic", "comic-book"],
    "cartoon": ["comic", "playful"], "typewriter": ["typewriter", "monospace"],
    "medieval": ["medieval", "blackletter"], "castle": ["medieval", "fantasy"], "magic": ["fantasy"],
    "wizard": ["fantasy"], "fairy": ["fantasy", "whimsical"], "fairytale": ["fantasy", "whimsical"],
    "sport": ["sports"], "athletic": ["sports"], "jersey": ["sports"], "business": ["corporate"],
    "professional": ["corporate", "serious"], "school": ["academic", "kids"], "formal": ["formal-script", "elegant"],
    "invite": ["invitation"], "invitations": ["invitation"], "ornate": ["ornamental", "decorative"],
}

from .lexicon import LEXICON

# The curated synonyms above win over the bigger everyday lexicon.
SYNONYMS = {**LEXICON, **SYNONYMS}

ALL_VALUES: dict[str, str] = {}  # value -> facet (first facet that lists it)
for _facet, _values in FACETS.items():
    for _v in _values:
        ALL_VALUES.setdefault(_v, _facet)


def vocab_version() -> str:
    """Changes whenever the vocabulary or synonyms change (used in cache keys)."""
    import hashlib
    import json
    blob = json.dumps([FACETS, sorted(SYNONYMS.items())], sort_keys=True)
    return hashlib.sha1(blob.encode()).hexdigest()[:12]


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace("’", "'")).strip()


STOPWORDS = {
    "a", "an", "the", "for", "and", "or", "with", "of", "to", "in", "on", "font", "fonts",
    "typeface", "typefaces", "something", "like", "that", "looks", "look", "feels", "feel", "kind", "style",
    "type", "my", "me", "some", "is", "it", "but", "not", "very", "really", "bit", "lot", "need", "want",
    "suitable", "good", "nice", "great", "best", "perfect", "from", "by", "at", "as", "be", "this", "these",
    "those", "would", "could", "should", "if", "what", "who", "which", "its", "it's", "are", "was", "were",
    "has", "have", "had", "can", "will", "just", "more", "less", "too", "so", "one", "ones", "any", "all",
    "use", "used", "using", "make", "made", "show", "find", "give", "please", "about", "into", "out", "up",
    "letters", "lettering", "text", "words", "design", "designs", "thing", "things", "stuff", "maybe", "kinda",
    "sort", "sorta", "ish", "somewhat", "quite", "pretty", "rather", "slightly", "extremely", "super",
}


def _stems(word: str) -> list[str]:
    """A few cheap English stems: plurals, -ing, -ed, -y, -ish, -ness, -ly."""
    out = []
    for suffix, repl in (("ies", "y"), ("es", ""), ("s", ""), ("ing", ""), ("ing", "e"), ("ed", ""),
                         ("ed", "e"), ("ness", ""), ("ish", ""), ("ly", ""), ("y", ""), ("er", ""), ("est", "")):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            out.append(word[: len(word) - len(suffix)] + repl)
    return out


_BASE_KEYS: list[str] | None = None


def _keys(extra_keys) -> list[str]:
    global _BASE_KEYS
    if _BASE_KEYS is None:
        _BASE_KEYS = sorted(set(SYNONYMS) | set(ALL_VALUES) | {v.replace("-", " ") for v in ALL_VALUES},
                            key=len, reverse=True)
    if not extra_keys:
        return _BASE_KEYS
    return sorted(set(_BASE_KEYS) | set(extra_keys), key=len, reverse=True)


def analyse(text: str, keywords: dict[str, list[str]] | None = None,
            known: set[str] | None = None) -> dict:
    """Split a query into what the library understands and what it doesn't.

    keywords: the user's own words -> tag values (they win over built-in synonyms).
    known:    free-form tags that exist in the library ("cyberpunk", "dot matrix").
    Returns {"values": [...], "terms": [matched words], "leftover": [unmatched content words]}.
    """
    keywords = {normalise(k): v for k, v in (keywords or {}).items()}
    known = {normalise(k) for k in (known or set())}
    q = " " + re.sub(r"[,.;:!?()\"']+", " ", normalise(text)) + " "
    found: list[str] = []
    terms: list[str] = []

    def take(key: str) -> None:
        if key in keywords:
            vals = keywords[key]
        elif key in SYNONYMS:
            vals = SYNONYMS[key]
        elif key in ALL_VALUES:
            vals = [key]
        elif key.replace(" ", "-") in ALL_VALUES:
            vals = [key.replace(" ", "-")]
        else:  # a free-form library tag
            vals = [key]
        if key in known and key not in vals:
            vals = [*vals, key]  # also match the library's own free-form tag
        for v in vals:
            if v not in found:
                found.append(v)
        terms.append(key)

    extra_keys = set(keywords) | known | {k.replace("-", " ") for k in known}
    for key in _keys(extra_keys):
        pat = " " + key + " "
        if pat in q:
            take(key if key in keywords or key in SYNONYMS or key in ALL_VALUES
                 or key.replace(" ", "-") in ALL_VALUES or key in known
                 else key.replace(" ", "-"))
            q = q.replace(pat, " | ")
    leftover: list[str] = []
    allkeys = set(_keys(extra_keys))
    for w in re.split(r"[\s|]+", q):
        if not w or len(w) < 2 or w in STOPWORDS:
            continue
        stem = next((s for s in _stems(w) if s in allkeys), None)
        if stem:
            take(stem if stem in keywords or stem in SYNONYMS or stem in ALL_VALUES or stem in known
                 else stem.replace(" ", "-"))
        else:
            leftover.append(w)
    # A multi-word library tag ("punk zine") also counts as its separate words ("punk", "zine").
    for t in list(terms):
        if " " in t and t in known:
            for v in analyse(t, keywords)["values"]:
                if v not in found:
                    found.append(v)
    return {"values": found, "terms": terms, "leftover": leftover}


def match_query(text: str, keywords: dict[str, list[str]] | None = None,
                known: set[str] | None = None) -> tuple[list[str], list[str]]:
    """Split a query into vocabulary values it names and leftover words.

    "spooky victorian condensed headline for a band" ->
        (["spooky", "victorian", "condensed", "headline", "rock", "metal"], [])
    """
    a = analyse(text, keywords, known)
    return a["values"], a["leftover"]
