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
    "extra": 1.0,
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

ALL_VALUES: dict[str, str] = {}  # value -> facet (first facet that lists it)
for _facet, _values in FACETS.items():
    for _v in _values:
        ALL_VALUES.setdefault(_v, _facet)


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace("’", "'")).strip()


def match_query(text: str) -> tuple[list[str], list[str]]:
    """Split a query into vocabulary values it names and leftover words.

    "spooky victorian condensed headline for a band" ->
        (["spooky", "victorian", "condensed", "headline", "rock", "metal"], ["for", "a"])
    """
    q = " " + normalise(text) + " "
    found: list[str] = []
    # longest phrases first, so "art deco" wins over "deco"
    keys = sorted(set(SYNONYMS) | set(ALL_VALUES) | {v.replace("-", " ") for v in ALL_VALUES},
                  key=len, reverse=True)
    for key in keys:
        pat = " " + key + " "
        if pat in q:
            if key in SYNONYMS:
                vals = SYNONYMS[key]
            else:
                vals = [key if key in ALL_VALUES else key.replace(" ", "-")]
            for v in vals:
                if v not in found:
                    found.append(v)
            q = q.replace(pat, " | ")
    leftover = [w for w in re.split(r"[\s|,.;:!?]+", q) if w and len(w) > 1]
    return found, leftover


STOPWORDS = {
    "a", "an", "the", "for", "and", "or", "with", "of", "to", "in", "on", "font", "fonts",
    "typeface", "something", "like", "that", "looks", "feels", "kind", "style", "type", "my",
    "me", "some", "is", "it", "but", "not", "very", "really", "bit", "lot", "need", "want",
}
