"""Vibe Search, literal-search fixes, keywords and the tag list. No font files, no paid API calls.

A synthetic library (families, styles and tags written straight into SQLite) stands in for
real fonts, and a fake Anthropic client returns canned interpretations.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from fontsearch import config, db, embed, search, tagger, vibe, vibe_session
from fontsearch.search import Filters, build_index
from fontsearch.vibe_models import InvalidInterpretation, validate

# name: (tags by facet, metadata overrides, description)
LIBRARY = {
    "Diesel Chrome Italic": ({"classification": ["display"], "mood": ["industrial", "bold", "sporty"],
                              "features": ["extended", "heavy", "italic-like"], "genre": ["sports", "logo"],
                              "extra": ["racing", "chrome"]},
                             {"weight_max": 900, "has_italic": 1, "width_class": 7}, "Heavy extended racing italic with chrome feel."),
    "Diesel Chrome Wide": ({"classification": ["display"], "mood": ["industrial", "bold", "sporty"],
                            "features": ["extended", "heavy"], "genre": ["sports"], "extra": ["racing"]},
                           {"weight_max": 900, "width_class": 8}, "Wide heavy racing display."),
    "Diesel Chrome Narrow": ({"classification": ["display"], "mood": ["industrial", "bold", "sporty"],
                              "features": ["extended", "heavy"], "genre": ["sports"], "extra": ["racing"]},
                             {"weight_max": 900}, "Another cut of the same racing display."),
    "Freight Block": ({"classification": ["sans-serif"], "mood": ["industrial", "serious"],
                       "features": ["heavy", "condensed"], "genre": ["signage", "poster"], "extra": ["stencil-like"]},
                      {"weight_max": 800, "width_class": 3}, "Condensed industrial block letters for warehouse signage."),
    "Groovy Disco": ({"classification": ["display"], "subclass": ["rounded"], "mood": ["playful", "nostalgic", "energetic"],
                      "era": ["1970s"], "features": ["rounded", "shadow"], "genre": ["rave", "poster"], "extra": ["disco"]},
                     {}, "Bouncy rounded 1970s disco lettering with a drop shadow."),
    "Funky Bubble": ({"classification": ["display"], "subclass": ["rounded"], "mood": ["playful", "cute"],
                      "era": ["1970s"], "features": ["rounded", "heavy"], "genre": ["kids"], "extra": ["bubble"]},
                     {"weight_max": 800}, "Fat bubble letters."),
    "Highway Brush": ({"classification": ["script"], "subclass": ["brush", "casual-script"], "mood": ["nostalgic", "friendly"],
                       "genre": ["signage", "retro-diner"], "features": ["brushy"], "extra": ["sign painting"]},
                      {"has_italic": 0}, "Hand-painted roadside sign script."),
    "Roadside Script": ({"classification": ["script"], "subclass": ["casual-script"], "mood": ["nostalgic", "warm"],
                         "genre": ["signage", "food"], "features": ["swashes"]}, {}, "Diner sign script with swashes."),
    "Vampire Didone": ({"classification": ["serif"], "subclass": ["didone"], "mood": ["elegant", "luxurious", "spooky"],
                        "era": ["victorian"], "features": ["high-contrast"], "genre": ["fashion", "horror"]},
                       {"weight_max": 700, "has_italic": 1}, "Razor sharp high contrast didone with a sinister edge."),
    "Velvet Didone": ({"classification": ["serif"], "subclass": ["didone"], "mood": ["elegant", "luxurious", "romantic"],
                       "features": ["high-contrast"], "genre": ["fashion", "wedding"]},
                      {"weight_max": 700, "has_italic": 1, "swedish": 1}, "Luxurious fashion didone."),
    "Corporate Grotesk": ({"classification": ["sans-serif"], "subclass": ["neo-grotesque"], "mood": ["corporate", "minimal", "serious"],
                           "genre": ["corporate", "ui", "body-text"], "features": ["low-contrast"]},
                          {"weight_max": 900, "weight_min": 100, "has_italic": 1, "swedish": 1, "is_variable": 1},
                          "Neutral corporate neo-grotesque."),
    "Gilded Corporate": ({"classification": ["serif"], "mood": ["luxurious", "corporate", "serious"],
                          "genre": ["corporate", "branding"], "features": ["high-contrast"]},
                         {"swedish": 1}, "Luxury bank serif."),
    "Blood Drip": ({"classification": ["display"], "mood": ["spooky", "aggressive"], "genre": ["horror", "halloween"],
                    "features": ["dripping", "heavy"], "extra": ["zombie", "slime"]},
                   {"weight_max": 900, "has_lowercase": 0}, "Dripping horror caps."),
    "Death Fraktur": ({"classification": ["blackletter"], "mood": ["aggressive", "dramatic"], "era": ["medieval"],
                       "genre": ["metal", "tattoo"], "features": ["ornamental"]}, {"weight_max": 900}, "Spiky metal blackletter."),
    "Wedding Fraktur": ({"classification": ["blackletter"], "mood": ["elegant", "classic"], "era": ["medieval"],
                         "genre": ["wedding", "invitation"], "features": ["swashes"]}, {}, "Refined blackletter for invitations."),
    "Pixel Pal": ({"classification": ["pixel"], "mood": ["playful", "nostalgic"], "era": ["1980s"], "genre": ["gaming"],
                   "extra": ["arcade", "punk zine"]}, {"is_mono": 1}, "8-bit arcade pixels."),
    "Code Mono": ({"classification": ["monospace"], "subclass": ["typewriter"], "mood": ["technical", "minimal"],
                   "genre": ["ui"], "features": ["monoline"]}, {"is_mono": 1, "has_italic": 1, "swedish": 1}, "Coding monospace."),
    "Rave Techno": ({"classification": ["display"], "subclass": ["techno"], "mood": ["futuristic", "energetic"],
                     "era": ["futuristic"], "genre": ["rave", "sci-fi"], "features": ["geometric-shapes"],
                     "extra": ["cyberpunk"]}, {}, "Angular techno display for raves."),
    "Neon Night": ({"classification": ["display"], "mood": ["energetic", "dreamy"], "era": ["1980s"], "genre": ["rave"],
                    "features": ["inline", "monoline"], "extra": ["neon sign", "cyberpunk"]}, {}, "Glowing neon tube lettering."),
    "Kids Round": ({"classification": ["sans-serif"], "subclass": ["rounded"], "mood": ["friendly", "cute", "playful"],
                    "genre": ["kids", "branding"], "features": ["rounded"]}, {"swedish": 1, "weight_max": 700}, "Soft rounded sans."),
    "Helvetica Neue": ({"classification": ["sans-serif"], "subclass": ["neo-grotesque"], "mood": ["minimal", "classic"],
                        "genre": ["corporate", "signage"]}, {"weight_max": 900, "has_italic": 1}, "The classic Swiss grotesque."),
    "Grunge Stamp": ({"classification": ["display"], "mood": ["grungy", "rebellious"], "era": ["1990s"],
                      "genre": ["punk", "poster"], "features": ["distressed", "textured"], "extra": ["stamp"]}, {},
                     "Rough rubber-stamp letters."),
}


def make_library(home: Path) -> config.Config:
    (home / "config.toml").write_text('font_dirs = []\nvibe_model = "fake-sonnet"\n')
    cfg = config.load(home)
    con = db.connect(cfg.db_path)
    for i, (name, (tags, meta, desc)) in enumerate(LIBRARY.items(), 1):
        row = {"weight_min": 400, "weight_max": 400, "width_class": 5, "has_italic": 0, "is_mono": 0,
               "has_lowercase": 1, "swedish": 0, "is_variable": 0, "is_symbol": 0, **meta}
        con.execute(
            """INSERT INTO families(id, key, name, style_count, weight_min, weight_max, width_class, has_italic, is_mono,
               has_lowercase, swedish, is_variable, is_symbol, description, tagged_at, needs_specimen, needs_tags)
               VALUES (?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '2026-01-01', 0, 0)""",
            (i, name.lower(), name, row["weight_min"], row["weight_max"], row["width_class"], row["has_italic"],
             row["is_mono"], row["has_lowercase"], row["swedish"], row["is_variable"], row["is_symbol"], desc))
        con.execute("INSERT INTO styles(family_id, path, face_index, ps_name, weight, italic) VALUES (?, ?, 0, ?, 400, 0)",
                    (i, f"/fonts/{name}.ttf", name.replace(" ", "")))
        for facet, vals in tags.items():
            for rank, v in enumerate(vals):
                con.execute("INSERT INTO tags(family_id, facet, value, rank, source) VALUES (?, ?, ?, ?, 'ai')",
                            (i, facet, v, rank))
        db.refresh_fts(con, i)
    con.commit()
    con.close()
    return cfg


@pytest.fixture()
def lib(tmp_path, monkeypatch):
    monkeypatch.setattr(embed, "available", lambda: False)
    cfg = make_library(tmp_path)
    con = db.connect(cfg.db_path)
    yield cfg, con
    con.close()


def names(results) -> list[str]:
    return [r["name"] if isinstance(r, dict) else r.name for r in results]


# ------------------------------------------------------------------ fake Claude

TRUCK = {
    "intent": "conceptual",
    "vibe_prompt": "A customised long-haul truck pulling into a roadside nightclub at midnight. Chrome, decals, neon.",
    "summary": "Industrial confidence meets expressive nightlife lettering.",
    "visual_references": ["custom truck decals", "hand-painted roadside signage"],
    "mood": ["confident", "playful"],
    "explicit_constraints": [],
    "directions": [
        {"id": "chrome-daddy", "title": "Chrome Daddy", "description": "Heavy automotive lettering.",
         "visual_reference": "a truck windshield", "semantic_query": "heavy extended automotive racing display",
         "attributes": [{"value": "industrial", "weight": 1.0}, {"value": "heavy", "weight": 0.95},
                        {"value": "extended", "weight": 0.85}, {"value": "sporty", "weight": 0.65}],
         "avoid": [{"value": "minimal", "weight": 0.5}], "concepts": ["chrome", "racing"]},
        {"id": "disco-diesel", "title": "Disco Diesel", "description": "Retro nightlife display.",
         "semantic_query": "groovy rounded 1970s disco display",
         "attributes": [{"value": "1970s", "weight": 1.0}, {"value": "rounded", "weight": 0.8},
                        {"value": "playful", "weight": 0.8}, {"value": "groovy", "weight": 0.5}],
         "concepts": ["disco"]},
        {"id": "midnight-highway", "title": "Midnight Highway", "description": "Hand-painted roadside signage.",
         "semantic_query": "hand painted sign script",
         "attributes": [{"value": "casual-script", "weight": 1.0}, {"value": "brush", "weight": 0.9},
                        {"value": "signage", "weight": 0.8}, {"value": "nostalgic", "weight": 0.6}],
         "concepts": ["roadside signs"]},
    ],
}


class FakeMessages:
    def __init__(self, answers):
        self.answers = list(answers)
        self.calls: list[dict] = []

    def create(self, **params):
        self.calls.append(params)
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(a, Exception):
            raise a
        content = [SimpleNamespace(type="tool_use", input=copy.deepcopy(a))] if a is not None else \
            [SimpleNamespace(type="text", text="no tool")]
        return SimpleNamespace(content=content, usage=SimpleNamespace(input_tokens=100, output_tokens=200))


class FakeClient:
    def __init__(self, *answers):
        self.messages = FakeMessages(answers or [TRUCK])

    def with_options(self, **_):
        return self


@pytest.fixture()
def fake(monkeypatch):
    holder = {"client": FakeClient()}
    monkeypatch.setattr(tagger, "client", lambda: holder["client"])

    def set_answers(*answers):
        holder["client"] = FakeClient(*answers)
        return holder["client"]
    holder["set"] = set_answers
    return holder


@pytest.fixture()
def api(lib, fake):
    from fastapi.testclient import TestClient
    from fontsearch import server
    cfg, con = lib
    vibe_session.update_settings(con, {"vibe_consent": True})
    return TestClient(server.create_app(cfg), headers={"X-Font-Search": "1"}), cfg, con, fake


# ------------------------------------------------------------------ literal search fixes (regressions)

def test_literal_vocabulary_search_unchanged(lib):
    _, con = lib
    assert names(search.search(con, "didone"))[:2] == ["Vampire Didone", "Velvet Didone"] or \
        set(names(search.search(con, "didone"))[:2]) == {"Vampire Didone", "Velvet Didone"}
    assert names(search.search(con, "monospace"))[0] == "Code Mono"
    assert "Blood Drip" not in names(search.search(con, "spooky -horror"))


def test_everyday_words_no_longer_return_nothing(lib):
    _, con = lib
    for q in ["ugly", "pastel", "gamer", "brutalist", "glamorous", "sad", "witchy"]:
        assert search.search(con, q), q


def test_free_form_library_tags_match_like_tags(lib):
    _, con = lib
    assert set(names(search.search(con, "cyberpunk"))[:2]) == {"Rave Techno", "Neon Night"}
    # a multi-word library tag still counts as its separate words
    res = names(search.search(con, "punk zine", limit=50))
    assert "Pixel Pal" in res and "Grunge Stamp" in res


def test_plurals_and_stems(lib):
    _, con = lib
    assert "Blood Drip" in names(search.search(con, "zombies"))
    assert "Diesel Chrome Italic" in names(search.search(con, "racing"))


def test_font_name_with_style_word(lib):
    _, con = lib
    assert names(search.search(con, "Helvetica Bold"))[0] == "Helvetica Neue"


def test_many_values_dont_collapse_to_one_result(lib):
    _, con = lib
    # three synonyms' worth of values used to cut everything below 45% of the top score
    assert len(search.search(con, "cyberpunk neon rave")) >= 2


def test_search_reports_unknown_words(lib):
    _, con = lib
    info = {}
    assert search.search(con, "zxqv", info=info) == []
    assert info["unknown"] == ["zxqv"]


def test_user_keywords_apply_to_whole_library(api):
    client, cfg, con, _ = api
    assert client.post("/api/keywords", json={"word": "Chrome Daddy", "values": ["heavy", "extended", "nonsense"]}).json() \
        == {"word": "chrome daddy", "values": ["heavy", "extended"]}
    top = names(search.search(con, "chrome daddy"))
    assert top[0].startswith("Diesel Chrome")
    assert client.post("/api/keywords", json={"word": "x", "values": ["nonsense"]}).status_code == 400
    client.post("/api/keywords/delete", json={"word": "chrome daddy"})
    assert client.get("/api/keywords").json()["keywords"] == []


def test_vocab_lists_every_tag_with_counts(api):
    client, *_ = api
    v = client.get("/api/vocab").json()
    facets = {f["facet"]: {x["value"]: x["count"] for x in f["values"]} for f in v["facets"]}
    assert facets["subclass"]["didone"] == 2 and facets["mood"]["spooky"] == 2
    assert set(facets) == {"classification", "subclass", "mood", "era", "genre", "features"}
    assert {"value": "racing", "count": 3} in v["extra"]


# ------------------------------------------------------------------ intent detection

LITERAL = ["Helvetica", "Bold condensed sans serif", "Gothic blackletter", "Elegant wedding script",
           "Heavy italic display", "Monospace", "1970s psychedelic", "Arial Bold", "spooky victorian"]
VIBE = ["A luxury hotel run by vampires", "Gay truck drivers from South America",
        "A font for a nightclub inside an abandoned bank", "Something that feels like a corporate fever dream",
        "If a chainsaw manufacturer launched a perfume"]


@pytest.mark.parametrize("q", LITERAL)
def test_literal_queries_stay_local(lib, q):
    _, con = lib
    assert vibe.detect_intent(q, con=con).mode == "literal"


@pytest.mark.parametrize("q", VIBE)
def test_conceptual_queries_use_vibe(lib, q):
    _, con = lib
    assert vibe.detect_intent(q, con=con).mode == "vibe"


def test_installed_font_name_is_literal(lib):
    _, con = lib
    i = vibe.detect_intent("Velvet Didone", con=con)
    assert i.mode == "literal" and i.font_name == "Velvet Didone"


def test_mixed_query(lib):
    _, con = lib
    assert vibe.detect_intent("bold condensed sans for a bank run by vampires", con=con).mode == "vibe"
    assert vibe.detect_intent("bold condensed sans for a poster", con=con).mode == "literal"


def test_benchmark_intents():
    """The local intent detector against all 60 benchmark queries."""
    bench = json.loads((Path(__file__).parent / "vibe_benchmark.json").read_text())["queries"]
    assert len(bench) >= 50
    misses = [b["query"] for b in bench if vibe.detect_intent(b["query"]).mode != b["mode"]]
    assert len(misses) <= 2, misses
    assert len({b["category"] for b in bench}) >= 10


# ------------------------------------------------------------------ validation

def test_validation_maps_to_vocabulary(lib):
    _, con = lib
    idx = build_index(con)
    interp, warnings = validate(TRUCK, "q", idx.known_extra)
    disco = interp.directions[1]
    vals = {a.value for a in disco.attributes}
    assert "1970s" in vals and "groovy" not in vals          # 'groovy' is a synonym -> 1970s / 1960s
    assert "1960s" in vals
    chrome = interp.directions[0]
    assert [a.value for a in chrome.avoids()] == ["minimal"]


def test_unsupported_attributes_kept_as_concepts(lib):
    _, con = lib
    raw = copy.deepcopy(TRUCK)
    raw["directions"][0]["attributes"].append({"value": "polished hubcaps", "weight": 0.7})
    interp, _ = validate(raw, "q", build_index(con).known_extra)
    assert "polished hubcaps" in interp.directions[0].concepts
    assert all(a.value != "polished hubcaps" for a in interp.directions[0].attributes)


def test_weights_are_clamped(lib):
    _, con = lib
    raw = copy.deepcopy(TRUCK)
    raw["directions"][0]["attributes"] = [{"value": "heavy", "weight": 7}, {"value": "industrial", "weight": -3},
                                          {"value": "sporty", "weight": "lots"}]
    interp, _ = validate(raw, "q", set())
    w = {a.value: a.weight for a in interp.directions[0].attributes}
    assert w["heavy"] == 1.0 and w["industrial"] == 0.0 and 0 <= w["sporty"] <= 1


def test_rejects_malformed_duplicate_and_empty_directions(lib):
    raw = copy.deepcopy(TRUCK)
    raw["directions"][1] = copy.deepcopy(raw["directions"][0]) | {"title": "Chrome Daddy Again", "id": "again"}
    raw["directions"][2] = {"title": "", "attributes": [{"value": "heavy", "weight": 1}]}
    raw["directions"].append({"title": "Nothing", "attributes": [{"value": "zzzz", "weight": 1}]})
    raw["directions"].append("not a dict")
    interp, warnings = validate(raw, "q", set())
    assert [d.title for d in interp.directions] == ["Chrome Daddy"]
    assert len(warnings) == 3
    with pytest.raises(InvalidInterpretation):
        validate({"vibe_prompt": "x", "directions": []}, "q", set())
    with pytest.raises(InvalidInterpretation):
        validate("not even a dict", "q", set())
    with pytest.raises(InvalidInterpretation):
        validate(TRUCK | {"vibe_prompt": ""}, "q", set())


def test_model_cannot_add_fonts_or_capabilities(lib):
    _, con = lib
    raw = copy.deepcopy(TRUCK)
    raw["directions"][0]["attributes"].append({"value": "Totally Real Font Pro", "weight": 1})
    raw["fonts"] = ["Totally Real Font Pro"]
    interp, _ = validate(raw, "q", build_index(con).known_extra)
    out = vibe.run(con, interp, vibe.parse_constraints("q"))
    assert "Totally Real Font Pro" not in names(out["all"])
    assert set(names(out["all"])) <= set(LIBRARY)


# ------------------------------------------------------------------ ranking

def _interp(con, raw=TRUCK):
    return vibe.interpret(copy.deepcopy(raw), "Gay truck drivers from South America", build_index(con))[0]


def test_each_direction_ranks_independently(lib):
    _, con = lib
    out = vibe.run(con, _interp(con), vibe.parse_constraints("x"))
    d = out["directions"]
    assert names(d["chrome-daddy"])[0].startswith("Diesel Chrome")
    assert names(d["disco-diesel"])[0] in ("Groovy Disco", "Funky Bubble")
    assert names(d["midnight-highway"])[0] in ("Highway Brush", "Roadside Script")


def test_all_matches_has_no_duplicates_and_mixes_directions(lib):
    _, con = lib
    out = vibe.run(con, _interp(con), vibe.parse_constraints("x"))
    all_names = names(out["all"])
    assert len(all_names) == len(set(all_names))
    first_six = {x for r in out["all"][:6] for x in r["directions"]}
    assert len(first_six) == 3


def test_diversity_keeps_one_family_line_from_crowding(lib):
    _, con = lib
    top4 = names(vibe.run(con, _interp(con), vibe.parse_constraints("x"))["directions"]["chrome-daddy"])[:4]
    assert sum(n.startswith("Diesel Chrome") for n in top4) <= 2


def test_all_matches_caps_one_family_line(lib):
    _, con = lib
    all_names = names(vibe.run(con, _interp(con), vibe.parse_constraints("x"))["all"])
    cuts = [i for i, n in enumerate(all_names) if n.startswith("Diesel Chrome")]
    others = len(all_names) - len(cuts)
    # a third cut of the same family waits until every other matching font has been shown
    assert len(cuts) < 3 or cuts[2] >= min(others, 10)


def test_diversity_never_promotes_a_poor_match():
    idx = SimpleNamespace(tags={1: {"m": ["a"]}, 2: {"m": ["a"]}, 3: {"m": ["z"]}},
                          fams={1: {"name": "Alpha One"}, 2: {"name": "Alpha Two"}, 3: {"name": "Zed"}})
    scored = [vibe.Scored(1, 1.0, {}, [], [], []), vibe.Scored(2, 0.95, {}, [], [], []),
              vibe.Scored(3, 0.1, {}, [], [], [])]
    assert [s.fid for s in vibe.diversify(scored, idx, k=3)] == [1, 2, 3]


def test_negative_preferences_lower_rank(lib):
    _, con = lib
    raw = copy.deepcopy(TRUCK)
    raw["directions"][0]["attributes"] = [{"value": "luxurious", "weight": 1.0}, {"value": "serious", "weight": 0.5}]
    raw["directions"][0]["avoid"] = []
    plain = names(vibe.run(con, _interp(con, raw), vibe.parse_constraints("x"))["directions"]["chrome-daddy"])
    raw["directions"][0]["avoid"] = [{"value": "corporate", "weight": 1.0}]
    avoided = names(vibe.run(con, _interp(con, raw), vibe.parse_constraints("x"))["directions"]["chrome-daddy"])
    assert plain.index("Gilded Corporate") < avoided.index("Gilded Corporate") or "Gilded Corporate" not in avoided
    assert avoided[0] in ("Vampire Didone", "Velvet Didone")


def test_explicit_exclusion_is_hard(lib):
    _, con = lib
    cons = vibe.parse_constraints("roadside signs but no script")
    assert cons.exclude == ["script"] and "No script" in cons.applied
    out = vibe.run(con, _interp(con), cons)
    assert "Highway Brush" not in names(out["all"]) and "Roadside Script" not in names(out["all"])


@pytest.mark.parametrize("text,check,label", [
    ("only italic fonts", lambda r: r["has_italic"], "Only fonts with italics"),
    ("must support swedish", lambda r: r["name"] in {"Velvet Didone", "Corporate Grotesk", "Gilded Corporate",
                                                      "Code Mono", "Kids Round"}, "Must have Swedish letters (å ä ö)"),
    ("nothing thinner than bold", lambda r: (r["weight_max"] or 0) >= 700, "Bold weight or heavier"),
    ("only variable fonts", lambda r: r["name"] == "Corporate Grotesk", "Only variable fonts"),
    ("must include lowercase letters", lambda r: r["name"] != "Blood Drip", "Must include lowercase letters"),
])
def test_hard_constraints(lib, text, check, label):
    _, con = lib
    cons = vibe.parse_constraints(text)
    assert label in cons.applied
    raw = copy.deepcopy(TRUCK)
    raw["directions"][0]["attributes"].append({"value": "luxurious", "weight": 0.9})
    out = vibe.run(con, _interp(con, raw), cons)
    assert all(check(r) for r in out["all"])


def test_unverifiable_requirements_are_reported_not_enforced(lib):
    cons = vibe.parse_constraints("free for commercial use and must support Swedish")
    assert "Licence terms (not in font files)" in cons.unsupported
    assert cons.filters.swedish is True


def test_semantic_similarity_used_when_available(lib, monkeypatch):
    _, con = lib
    interp = _interp(con)
    without = names(vibe.run(con, interp, vibe.parse_constraints("x"))["directions"]["disco-diesel"])
    monkeypatch.setattr(embed, "available", lambda: True)
    target = con.execute("SELECT id FROM families WHERE name = 'Neon Night'").fetchone()[0]
    monkeypatch.setattr(embed, "similarities", lambda c, q: {fid: (1.0 if fid == target else 0.0)
                                                            for (fid,) in c.execute("SELECT id FROM families")})
    with_sem = names(vibe.run(con, interp, vibe.parse_constraints("x"))["directions"]["disco-diesel"])
    assert "Neon Night" in with_sem
    assert with_sem.index("Neon Night") < (without.index("Neon Night") if "Neon Night" in without else 999)


def test_explanations_only_state_indexed_facts(lib):
    _, con = lib
    out = vibe.run(con, _interp(con), vibe.parse_constraints("x"))
    top = out["directions"]["chrome-daddy"][0]
    assert top["why"].startswith("Chrome Daddy:") and "%" not in top["why"]
    for r in out["all"]:
        mentioned = [w for w in ("heavy", "extended", "industrial", "sporty") if f" {w}" in r["why"].lower()]
        tags = {v for vs in r["tags"].values() for v in vs}
        assert all(w in tags for w in mentioned), (r["name"], r["why"])


# ------------------------------------------------------------------ sessions, refinement, cache (through the API)

def test_vibe_interpret_end_to_end(api):
    client, cfg, con, fake = api
    r = client.post("/api/vibe/interpret", json={"query": "Gay truck drivers from South America", "request_id": 7}).json()
    assert r["ok"] and r["request_id"] == 7
    assert [d["title"] for d in r["directions"]] == ["Chrome Daddy", "Disco Diesel", "Midnight Highway"]
    assert r["interpretation"]["vibe_prompt"].startswith("A customised long-haul truck")
    assert all(d["results"] for d in r["directions"]) and r["results"]
    assert len(fake["client"].messages.calls) == 1


def test_request_sends_only_the_query_and_vocabulary(api):
    client, cfg, con, fake = api
    client.post("/api/vibe/interpret", json={"query": "A luxury hotel run by vampires"})
    sent = json.dumps(fake["client"].messages.calls[0])
    assert "A luxury hotel run by vampires" in sent and "didone" in sent
    for private in ("/fonts/", ".ttf", "Vampire Didone", "Velvet Didone"):
        assert private not in sent
    assert "sk-ant" not in sent


def test_structured_edits_rerank_without_ai(api):
    client, cfg, con, fake = api
    r = client.post("/api/vibe/interpret", json={"query": "Gay truck drivers from South America"}).json()
    sid = r["id"]
    before = names(next(d for d in r["directions"] if d["id"] == "chrome-daddy")["results"])
    r2 = client.post("/api/vibe/search", json={"session_id": sid, "ops": [
        {"op": "remove", "value": "industrial", "direction": "chrome-daddy"},
        {"op": "remove", "value": "sporty", "direction": "chrome-daddy"},
        {"op": "remove", "value": "extended", "direction": "chrome-daddy"},
        {"op": "weight", "value": "heavy", "weight": 0.2, "direction": "chrome-daddy"},
        {"op": "add", "value": "spooky", "weight": 1.0, "direction": "chrome-daddy"},
    ]}).json()
    after = names(next(d for d in r2["directions"] if d["id"] == "chrome-daddy")["results"])
    assert after != before and after[0] in ("Blood Drip", "Vampire Didone")
    assert len(fake["client"].messages.calls) == 1   # still only the first request
    chrome = next(d for d in r2["directions"] if d["id"] == "chrome-daddy")
    assert {a["value"] for a in chrome["attributes"]} >= {"heavy", "spooky"}
    assert "industrial" not in {a["value"] for a in chrome["attributes"]}


def test_mark_unwanted_and_lock(api):
    client, *_ = api
    sid = client.post("/api/vibe/interpret", json={"query": "Gay truck drivers from South America"}).json()["id"]
    r = client.post("/api/vibe/search", json={"session_id": sid, "ops": [
        {"op": "avoid", "value": "playful", "direction": "disco-diesel"},
        {"op": "lock", "value": "rounded", "direction": "disco-diesel"}]}).json()
    disco = next(d for d in r["directions"] if d["id"] == "disco-diesel")
    attrs = {a["value"]: a for a in disco["attributes"]}
    assert attrs["playful"]["kind"] == "avoid" and attrs["rounded"]["locked"]


def test_undo_redo_reset(api):
    client, *_ = api
    sid = client.post("/api/vibe/interpret", json={"query": "Gay truck drivers from South America"}).json()["id"]
    edit = {"session_id": sid, "ops": [{"op": "remove", "value": "brush", "direction": "midnight-highway"}]}
    def vals(r):
        return {a["value"] for a in next(d for d in r["directions"] if d["id"] == "midnight-highway")["attributes"]}
    r = client.post("/api/vibe/search", json=edit).json()
    assert "brush" not in vals(r) and r["can_undo"]
    r = client.post("/api/vibe/undo", json={"session_id": sid}).json()
    assert "brush" in vals(r) and r["can_redo"]
    r = client.post("/api/vibe/redo", json={"session_id": sid}).json()
    assert "brush" not in vals(r)
    r = client.post("/api/vibe/reset", json={"session_id": sid}).json()
    assert "brush" in vals(r) and r["can_undo"]


def test_refinement_keeps_context_locks_and_removals(api):
    client, cfg, con, fake = api
    refined = copy.deepcopy(TRUCK)
    refined["vibe_prompt"] = "The same truck, now headlining Pride: sequins on chrome."
    refined["directions"][0]["attributes"] = [{"value": "dramatic", "weight": 1.0}, {"value": "swashes", "weight": 0.8},
                                              {"value": "industrial", "weight": 0.6}]
    fake["set"](TRUCK, refined)
    sid = client.post("/api/vibe/interpret", json={"query": "Gay truck drivers from South America"}).json()["id"]
    client.post("/api/vibe/search", json={"session_id": sid, "ops": [
        {"op": "lock", "value": "heavy", "direction": "chrome-daddy"},
        {"op": "remove", "value": "industrial", "direction": "chrome-daddy"}]})
    r = client.post("/api/vibe/refine", json={"session_id": sid, "instruction": "More gay, less truck.",
                                              "direction": "chrome-daddy"}).json()
    assert r["ok"], r
    chrome = next(d for d in r["directions"] if d["id"] == "chrome-daddy")
    vals = {a["value"] for a in chrome["attributes"]}
    assert "heavy" in vals and "dramatic" in vals and "industrial" not in vals
    assert r["refinements"] == ["More gay, less truck."]
    sent = fake["client"].messages.calls[-1]["messages"][0]["content"]
    assert "More gay, less truck." in sent and "Chrome Daddy" in sent and "heavy" in sent
    assert "'chrome-daddy' only" in sent
    # untouched directions stay exactly as they were
    assert next(d for d in r["directions"] if d["id"] == "midnight-highway")["title"] == "Midnight Highway"
    # undo takes the refinement back, including from the context of the next one
    r = client.post("/api/vibe/undo", json={"session_id": sid}).json()
    assert r["refinements"] == []


def test_refinement_context_is_bounded(api):
    client, cfg, con, fake = api
    sid = client.post("/api/vibe/interpret", json={"query": "Gay truck drivers from South America"}).json()["id"]
    for i in range(8):
        client.post("/api/vibe/refine", json={"session_id": sid, "instruction": f"step {i}"})
    sent = fake["client"].messages.calls[-1]["messages"][0]["content"]
    assert "step 7" in sent and "step 2" not in sent and len(sent) < 14000


def test_combine_directions(api):
    client, cfg, con, fake = api
    sid = client.post("/api/vibe/interpret", json={"query": "Gay truck drivers from South America"}).json()["id"]
    client.post("/api/vibe/refine", json={"session_id": sid, "instruction": "Combine the first and third",
                                          "combine": ["Chrome Daddy", "Midnight Highway"]})
    assert "Merge the directions Chrome Daddy and Midnight Highway" in fake["client"].messages.calls[-1]["messages"][0]["content"]


def test_brief_edit_triggers_new_interpretation(api):
    client, cfg, con, fake = api
    sid = client.post("/api/vibe/interpret", json={"query": "Gay truck drivers from South America"}).json()["id"]
    r = client.post("/api/vibe/refine", json={"session_id": sid, "instruction": "", "brief": "Chrome and roses."}).json()
    assert r["interpretation"]["vibe_prompt"] == "Chrome and roses."
    assert len(fake["client"].messages.calls) == 2


def test_cache_hit_and_regenerate_bypass(api):
    client, cfg, con, fake = api
    a = client.post("/api/vibe/interpret", json={"query": "A luxury hotel run by vampires"}).json()
    b = client.post("/api/vibe/interpret", json={"query": "  a LUXURY hotel run by vampires "}).json()
    assert len(fake["client"].messages.calls) == 1 and b["cached"] and not a["cached"]
    client.post("/api/vibe/regenerate", json={"session_id": b["id"]})
    assert len(fake["client"].messages.calls) == 2
    assert "differ from these earlier ones" in fake["client"].messages.calls[-1]["messages"][0]["content"]


def test_cache_key_changes_with_model_prompt_and_vocab(monkeypatch):
    k = vibe_session.cache_key("q", None, "m1")
    assert k == vibe_session.cache_key(" Q ", None, "m1")
    assert k != vibe_session.cache_key("q", None, "m2")
    monkeypatch.setattr(vibe_session, "PROMPT_VERSION", "vibe-999")
    assert k != vibe_session.cache_key("q", None, "m1")
    monkeypatch.setattr(vibe_session, "vocab_version", lambda: "other")
    assert k != vibe_session.cache_key("q", None, "m1")


def test_cache_can_be_disabled_and_cleared(api):
    client, cfg, con, fake = api
    client.post("/api/vibe/settings", json={"vibe_cache": False})
    client.post("/api/vibe/interpret", json={"query": "A luxury hotel run by vampires"})
    client.post("/api/vibe/interpret", json={"query": "A luxury hotel run by vampires"})
    assert len(fake["client"].messages.calls) == 2
    client.post("/api/vibe/settings", json={"vibe_cache": True})
    client.post("/api/vibe/interpret", json={"query": "A luxury hotel run by vampires"})
    assert client.get("/api/vibe/settings").json()["cached"] == 1
    assert client.post("/api/vibe/cache/clear").json()["cleared"] == 1


def test_library_change_reranks_cached_interpretation(api):
    client, cfg, con, fake = api
    client.post("/api/vibe/interpret", json={"query": "Gay truck drivers from South America"})
    con.execute("DELETE FROM families WHERE name LIKE 'Diesel Chrome%'")
    con.commit()
    r = client.post("/api/vibe/interpret", json={"query": "Gay truck drivers from South America"}).json()
    assert r["cached"] and not any(n.startswith("Diesel Chrome") for n in names(r["results"]))


# ------------------------------------------------------------------ failures and privacy

@pytest.mark.parametrize("exc_name,code", [
    ("APIConnectionError", "offline"), ("RateLimitError", "rate_limited"),
    ("APITimeoutError", "timeout"), ("AuthenticationError", "bad_key"),
])
def test_api_failures_fall_back_to_local_search(api, exc_name, code):
    client, cfg, con, fake = api
    err = type(exc_name, (Exception,), {})("boom")
    fake["set"](err)
    r = client.post("/api/vibe/interpret", json={"query": "spooky luxury hotel run by vampires", "request_id": 3}).json()
    assert not r["ok"] and r["fallback"] and r["error"]["code"] == code and r["request_id"] == 3
    assert r["results"]                       # local results still shown
    assert "Vampire Didone" in names(r["results"])


def test_missing_key_falls_back(api, monkeypatch):
    client, cfg, con, fake = api
    monkeypatch.setattr(tagger, "client", lambda: (_ for _ in ()).throw(tagger.MissingKey("none")))
    r = client.post("/api/vibe/interpret", json={"query": "a luxury hotel run by vampires"}).json()
    assert r["error"]["code"] == "no_key" and r["fallback"]


def test_malformed_model_answer_is_not_presented_as_success(api):
    client, cfg, con, fake = api
    fake["set"]({"vibe_prompt": "x", "directions": [{"title": "Bad", "attributes": [{"value": "zzz"}]}]})
    r = client.post("/api/vibe/interpret", json={"query": "a luxury hotel run by vampires"}).json()
    assert not r["ok"] and r["error"]["code"] == "bad_response"
    fake["set"](None)  # no tool call at all
    r = client.post("/api/vibe/interpret", json={"query": "a different hotel run by vampires"}).json()
    assert r["error"]["code"] == "bad_response"


def test_refine_failure_keeps_the_current_interpretation(api):
    client, cfg, con, fake = api
    sid = client.post("/api/vibe/interpret", json={"query": "Gay truck drivers from South America"}).json()["id"]
    fake["client"].messages.answers = [type("APIConnectionError", (Exception,), {})("down")]
    r = client.post("/api/vibe/refine", json={"session_id": sid, "instruction": "less truck"}).json()
    assert not r["ok"] and r["error"]["code"] == "offline"
    assert [d["title"] for d in r["directions"]] == ["Chrome Daddy", "Disco Diesel", "Midnight Highway"]


def test_consent_required_before_first_request(api):
    client, cfg, con, fake = api
    vibe_session.update_settings(con, {"vibe_consent": False})
    r = client.post("/api/vibe/interpret", json={"query": "a luxury hotel run by vampires"}).json()
    assert r["error"]["code"] == "consent_required" and "sent to Anthropic" in r["error"]["message"]
    assert fake["client"].messages.calls == [] and r["results"]


def test_vibe_can_be_turned_off(api):
    client, cfg, con, fake = api
    client.post("/api/vibe/settings", json={"vibe_enabled": False})
    r = client.post("/api/vibe/interpret", json={"query": "a luxury hotel run by vampires"}).json()
    assert r["error"]["code"] == "disabled" and fake["client"].messages.calls == []
    # ordinary searches never go to the AI
    client.get("/api/search", params={"q": "a luxury hotel run by vampires"})
    assert fake["client"].messages.calls == []


def test_history_only_kept_when_enabled(api):
    client, cfg, con, fake = api
    client.post("/api/vibe/interpret", json={"query": "a luxury hotel run by vampires"})
    assert con.execute("SELECT COUNT(*) FROM vibe_history").fetchone()[0] == 0
    client.post("/api/vibe/settings", json={"vibe_history": True})
    client.post("/api/vibe/interpret", json={"query": "a luxury hotel run by vampires"})
    assert con.execute("SELECT COUNT(*) FROM vibe_history").fetchone()[0] == 1
    client.post("/api/vibe/settings", json={"vibe_history": False})
    assert con.execute("SELECT COUNT(*) FROM vibe_history").fetchone()[0] == 0


def test_sessions_are_independent_and_requests_carry_ids(api):
    client, *_ = api
    a = client.post("/api/vibe/interpret", json={"query": "Gay truck drivers from South America", "request_id": 1}).json()
    b = client.post("/api/vibe/interpret", json={"query": "a luxury hotel run by vampires", "request_id": 2}).json()
    assert a["id"] != b["id"] and (a["request_id"], b["request_id"]) == (1, 2)
    r = client.post("/api/vibe/search", json={"session_id": a["id"], "request_id": 9,
                                              "ops": [{"op": "remove", "value": "brush", "direction": "midnight-highway"}]}).json()
    assert r["request_id"] == 9 and r["version"] > a["version"]
    assert client.post("/api/vibe/search", json={"session_id": "nope"}).status_code == 404


def test_concurrent_edits_are_serialised(api):
    client, *_ = api
    from concurrent.futures import ThreadPoolExecutor
    sid = client.post("/api/vibe/interpret", json={"query": "Gay truck drivers from South America"}).json()["id"]
    def edit(i):
        return client.post("/api/vibe/search", json={"session_id": sid, "ops": [
            {"op": "weight", "value": "heavy", "weight": i / 10, "direction": "chrome-daddy"}]}).json()["version"]
    with ThreadPoolExecutor(4) as pool:
        versions = list(pool.map(edit, range(8)))
    assert len(set(versions)) == 8


def test_no_results_explains_the_blocking_requirement(api):
    client, cfg, con, fake = api
    r = client.post("/api/vibe/interpret", json={
        "query": "Gay truck drivers from South America, only variable fonts, must support cyrillic"}).json()
    assert r["results"] == [] and "Must support Cyrillic" in r["empty_reason"]
    assert "Remove that requirement" in r["empty_reason"]


def test_empty_library(tmp_path, fake, monkeypatch):
    from fastapi.testclient import TestClient
    from fontsearch import server
    (tmp_path / "config.toml").write_text("font_dirs = []\n")
    cfg = config.load(tmp_path)
    c = db.connect(cfg.db_path)
    vibe_session.update_settings(c, {"vibe_consent": True})
    client = TestClient(server.create_app(cfg), headers={"X-Font-Search": "1"})
    r = client.post("/api/vibe/interpret", json={"query": "a luxury hotel run by vampires"}).json()
    assert r["results"] == [] and "library is empty" in r["empty_reason"]


def test_writes_need_the_header(api):
    client, *_ = api
    from fastapi.testclient import TestClient
    bare = TestClient(client.app)
    assert bare.post("/api/vibe/interpret", json={"query": "x"}).status_code == 403
    assert bare.post("/api/keywords", json={"word": "x", "values": ["heavy"]}).status_code == 403
