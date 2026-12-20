"""End-to-end tests with fake AI results (no API calls).

Set FONTSEARCH_TEST_FONTS to a folder of fonts that includes some Google Fonts (default ~/Library/Fonts).
"""

import os
import shutil
from pathlib import Path

import pytest

from fontsearch import config, db, scan, search, specimen, tagger

FONT_SRC = Path(os.environ.get("FONTSEARCH_TEST_FONTS", "~/Library/Fonts")).expanduser()

FAKE = {
    "creepster": {"classification": ["display"], "mood": ["spooky", "playful"], "era": ["timeless"],
                  "genre": ["horror", "halloween"], "features": ["dripping", "caps-only", "heavy"],
                  "description": "Dripping horror caps.", "resembles": [], "confidence": "high"},
    "playfair display": {"classification": ["serif"], "subclass": ["didone"], "mood": ["elegant", "luxurious"],
                         "era": ["contemporary"], "genre": ["editorial", "fashion", "wedding"],
                         "features": ["high-contrast"], "description": "High-contrast didone.",
                         "resembles": ["Didot", "Bodoni"], "confidence": "high"},
    "press start 2p": {"classification": ["pixel"], "mood": ["playful", "nostalgic"], "era": ["1980s"],
                       "genre": ["gaming"], "features": ["monoline"], "extra": ["arcade cabinet"],
                       "description": "8-bit arcade pixel font.", "resembles": [], "confidence": "high"},
    "fredoka": {"classification": ["sans-serif"], "subclass": ["rounded"], "mood": ["friendly", "cute", "playful"],
                "era": ["contemporary"], "genre": ["kids", "branding"], "features": ["rounded"],
                "description": "Soft rounded sans.", "resembles": [], "confidence": "high"},
    "great vibes": {"classification": ["script"], "subclass": ["formal-script"], "mood": ["elegant", "romantic"],
                    "era": ["timeless"], "genre": ["wedding", "invitation"], "features": ["swashes"],
                    "description": "Flowing formal script.", "resembles": [], "confidence": "high",
                    "not-a-facet": ["ignored"]},
}


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    home = tmp_path_factory.mktemp("fshome")
    fonts = home / "fonts"
    fonts.mkdir()
    for p in FONT_SRC.rglob("*.ttf"):
        if "Emoji" not in p.name:
            shutil.copy(p, fonts / p.name)
    (home / "config.toml").write_text(f'font_dirs = ["{fonts}"]\n')
    cfg = config.load(home)
    con = db.connect(cfg.db_path)
    rep = scan.scan(cfg, con)
    keys = {r["key"] for r in con.execute("SELECT key FROM families")}
    missing = (set(FAKE) | {"lobster", "monoton"}) - keys
    if missing:
        pytest.skip(f"test fonts missing ({', '.join(sorted(missing))}); set FONTSEARCH_TEST_FONTS "
                    "to a folder with these Google Fonts")
    done, errors = specimen.render_pending(cfg, con)
    assert done == rep.families_total and not errors
    for fam in con.execute("SELECT id, key FROM families"):
        if fam["key"] in FAKE:
            tagger.apply_result(con, fam["id"], FAKE[fam["key"]], "fake-model")
    con.commit()
    return cfg, con, fonts


def fid(con, key):
    return con.execute("SELECT id FROM families WHERE key = ?", (key,)).fetchone()["id"]


def top(con, q, **kw):
    return [r.name for r in search.search(con, q, **kw)]


def test_rescan_is_incremental(env):
    cfg, con, _ = env
    rep = scan.scan(cfg, con)
    assert rep.files_new_or_changed == 0 and rep.families_changed == 0


def test_vocab_search(env):
    _, con, _ = env
    assert top(con, "creepy halloween")[0] == "Creepster"
    assert top(con, "fancy wedding script")[0] == "Great Vibes"
    assert top(con, "8-bit arcade")[0] == "Press Start 2P"
    assert top(con, "friendly rounded sans for kids")[0] == "Fredoka"


def test_exclusion(env):
    _, con, _ = env
    names = top(con, "elegant wedding -script")
    assert "Great Vibes" not in names and names[0] == "Playfair Display"


def test_keyword_and_resembles(env):
    _, con, _ = env
    assert top(con, "like Didot")[0] == "Playfair Display"
    assert top(con, "Lobster")[0] == "Lobster"  # untagged family found by name


def test_filters(env):
    _, con, _ = env
    names = top(con, "", filters=search.Filters(italic=True))
    assert "Playfair Display" in names and "Creepster" not in names


def test_unknown_values_go_to_extra(env):
    _, con, _ = env
    tags = db.active_tags(con, fid(con, "great vibes"))
    assert "not-a-facet" not in tags and "ignored" not in str(tags.get("subclass", []))


def test_manual_edits_survive_retag(env):
    _, con, _ = env
    f = fid(con, "creepster")
    search.edit_tags(con, f, add=[("genre", "metal")], remove=[("mood", "playful")])
    tagger.apply_result(con, f, FAKE["creepster"], "fake-model")  # simulated re-tag
    tags = db.active_tags(con, f)
    assert "metal" in tags["genre"] and "playful" not in tags["mood"]
    assert top(con, "metal")[0] == "Creepster"


def test_specimen_request_shape(env):
    cfg, con, _ = env
    fam = con.execute("SELECT * FROM families WHERE key = 'creepster'").fetchone()
    p = tagger.build_params(cfg, fam)
    assert p["tool_choice"]["name"] == "record_font_tags"
    assert p["messages"][0]["content"][0]["type"] == "image"
    est = tagger.estimate(cfg, [fam])
    assert 300 < est["input_tokens"] < 4000


def test_file_removal(env):
    cfg, con, fonts = env
    victim = next(fonts.glob("Monoton*.ttf"))
    moved = victim.with_suffix(".bak")
    victim.rename(moved)
    try:
        rep = scan.scan(cfg, con)
        assert rep.files_removed == 1
        assert con.execute("SELECT 1 FROM families WHERE key = 'monoton'").fetchone() is None
    finally:
        moved.rename(victim)
        scan.scan(cfg, con)


def test_server(env):
    from fastapi.testclient import TestClient
    from fontsearch.server import create_app
    cfg, con, _ = env
    c = TestClient(create_app(cfg))
    r = c.get("/api/search", params={"q": "spooky"}).json()
    assert r["results"][0]["name"] == "Creepster"
    sid = r["results"][0]["preview_style_id"]
    font = c.get(f"/api/font/{sid}")
    assert font.status_code == 200 and font.headers["content-type"].startswith("font/")
    fam_id = r["results"][0]["id"]
    assert c.get(f"/api/specimen/{fam_id}").status_code == 200
    d = c.get(f"/api/family/{fam_id}").json()
    assert d["name"] == "Creepster" and d["styles"]
    assert c.patch(f"/api/family/{fam_id}/tags", json={"add": [["mood", "x"]]}).status_code == 403
    assert c.post("/api/quit").status_code == 403  # writes need the header (blocks other websites)
    t = c.patch(f"/api/family/{fam_id}/tags", json={"add": [["mood", "rebellious"]]},
                headers={"X-Font-Search": "1"}).json()
    assert "rebellious" in t["mood"]
    assert "<title>Font Search</title>" in c.get("/").text
    meta = c.get("/api/meta").json()
    assert meta["families"] >= 10 and meta["refresh"]["state"] == "idle"


def test_refresh_without_key(env, monkeypatch):
    from fontsearch import refresh
    cfg, con, _ = env
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(tagger, "_KEY", None)
    refresh.run(cfg)
    snap = refresh.snapshot()
    assert snap["state"] == "idle"
    untagged = con.execute("SELECT COUNT(*) FROM families WHERE needs_tags = 1").fetchone()[0]
    assert (untagged == 0) or ("API key" in snap["message"])


def test_image_style_query_is_selective(env):
    """An image gives many tags; fonts sharing one common tag must not all count as matches."""
    _, con, _ = env
    total = con.execute("SELECT COUNT(*) FROM families").fetchone()[0]
    facets = {"classification": ["display", "decorative"], "mood": ["spooky", "playful", "bold"],
              "era": ["timeless"], "genre": ["horror", "halloween", "poster"],
              "features": ["dripping", "caps-only", "heavy"]}
    res = search.search(con, "", facets=facets, limit=200, semantic=False)
    assert res[0].name == "Creepster"
    assert len(res) < total / 2


def test_mac_app_api(env):
    from fastapi.testclient import TestClient
    from fontsearch.server import create_app
    cfg, con, _ = env
    c = TestClient(create_app(cfg))
    h = {"X-Font-Search": "1"}
    lib = c.get("/api/library").json()
    assert lib["total"] >= 10 and any(k["name"] == "script" for k in lib["kinds"])
    r = c.get("/api/search", params={"kind": "script"}).json()["results"]
    assert [x["name"] for x in r] == ["Great Vibes"]
    assert r[0]["preview_ps_name"] and r[0]["preview_path"].endswith(".ttf")
    fid = r[0]["id"]
    assert c.post(f"/api/family/{fid}/favorite", json={"on": True}, headers=h).json()["favorite"]
    favs = c.get("/api/search", params={"favorites": "true"}).json()["results"]
    assert [x["name"] for x in favs] == ["Great Vibes"] and favs[0]["favorite"]
    assert "list" not in c.get(f"/api/family/{fid}").json()["tags"]
    c.post(f"/api/family/{fid}/favorite", json={"on": False}, headers=h)
    assert c.get("/api/search", params={"favorites": "true"}).json()["results"] == []
    assert c.get("/api/library").json()["favorites"] == 0


def test_folders_and_key_api(env, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from fontsearch.server import create_app
    from fontsearch import refresh
    cfg, con, fonts = env
    monkeypatch.setattr(refresh, "start", lambda cfg: None)  # no background scan in this test
    c = TestClient(create_app(cfg))
    h = {"X-Font-Search": "1"}
    before = c.get("/api/folders").json()["folders"]
    assert any(f["resolved"] == str(fonts) for f in before)
    extra = tmp_path / "more fonts"
    extra.mkdir()
    after = c.post("/api/folders", json={"add": [str(extra)]}, headers=h).json()["folders"]
    assert any(f["resolved"] == str(extra) for f in after)
    assert config.load(cfg.home).font_dirs[-1] == extra
    after = c.post("/api/folders", json={"remove": [str(extra)]}, headers=h).json()["folders"]
    assert not any(f["resolved"] == str(extra) for f in after)
    assert c.post("/api/folders", json={"add": [str(tmp_path / "missing")]}, headers=h).status_code == 400
    assert c.post("/api/key", json={"key": ""}, headers=h).status_code == 400
    assert c.get("/api/library").json()["api"] == 2
