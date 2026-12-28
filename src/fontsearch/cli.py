"""Command line: fontsearch <command>. Run `fontsearch -h` for the list."""

from __future__ import annotations

import argparse
import json
import mimetypes
import re
import sys
import tomllib
from pathlib import Path

from . import config, db, embed, scan, search, specimen, tagger


def _bar(n: int, total: int, label) -> None:
    width = 28
    done = int(width * n / max(total, 1))
    name = str(label)[-38:]
    sys.stderr.write(f"\r  [{'#' * done}{'.' * (width - done)}] {n}/{total} {name:<38}")
    if n >= total:
        sys.stderr.write("\n")
    sys.stderr.flush()


def _open():
    cfg = config.load()
    return cfg, db.connect(cfg.db_path)


def _family(con, name: str):
    rows = con.execute("SELECT * FROM families WHERE name LIKE ? ORDER BY length(name)", (f"%{name}%",)).fetchall()
    if not rows:
        sys.exit(f"No family matches '{name}'.")
    exact = [r for r in rows if r["name"].lower() == name.lower()]
    return exact[0] if exact else rows[0]


# ---------------------------------------------------------------- commands

def cmd_setup(a):
    cfg, con = _open()
    print(f"Data folder: {cfg.home}")
    print(f"Config:      {cfg.config_path}")
    print("Font folders:")
    for d in cfg.font_dirs:
        print(f"  {'ok     ' if d.exists() else 'missing'} {d}")
    try:
        tagger.api_key()
        print("API key:     found")
    except tagger.MissingKey as e:
        print(f"API key:     missing\n{e}")
    print(f"Semantic search: {'on' if embed.available() else 'off (pip extra: semantic)'}")


def cmd_add_folder(a):
    cfg = config.load()
    dirs = config.raw_font_dirs(cfg)
    for p in a.paths:
        p = str(Path(p).expanduser().resolve())
        if not Path(p).is_dir():
            sys.exit(f"Not a folder: {p}")
        dirs.append(p)
    dirs = config.save_font_dirs(cfg, dirs)
    print("Font folders:\n" + "\n".join(f"  {d}" for d in dirs))
    print("Run `fontsearch scan` to index them.")


def cmd_scan(a):
    cfg, con = _open()
    print("Scanning font folders...")
    rep = scan.scan(cfg, con, progress=_bar if sys.stderr.isatty() else None)
    print(f"  {rep.files_seen} files, {rep.files_new_or_changed} new or changed, {rep.files_removed} removed, "
          f"{rep.duplicates} duplicates, {rep.files_skipped} unreadable")
    print(f"  {rep.families_total} families ({rep.families_changed} changed)")
    print("Rendering specimens...")
    done, errors = specimen.render_pending(cfg, con, force=a.rerender,
                                           progress=_bar if sys.stderr.isatty() else None)
    print(f"  {done} rendered")
    for e in errors:
        print(f"  ! {e}")
    left = con.execute("SELECT COUNT(*) FROM families WHERE needs_tags = 1").fetchone()[0]
    if left:
        print(f"{left} families need tags. Next: `fontsearch tag` (or `fontsearch estimate` first).")


def cmd_estimate(a):
    cfg, con = _open()
    fams = tagger.pending(con, retag=a.retag)
    e = tagger.estimate(cfg, fams)
    print(f"{e['families']} families to tag")
    print(f"~{e['input_tokens']:,} input tokens, ~{e['output_tokens']:,} output tokens with {cfg.tag_model}")
    print("Check current prices at https://www.anthropic.com/pricing. `--batch` halves the cost.")


def cmd_tag(a):
    cfg, con = _open()
    names = [n.strip() for n in a.names.split(",")] if a.names else None
    fams = tagger.pending(con, limit=a.limit, retag=a.retag, names=names)
    if not fams:
        print("Nothing to tag.")
        return
    try:
        tagger.api_key()
    except tagger.MissingKey as e:
        sys.exit(str(e))
    if a.batch:
        bid = tagger.batch_submit(cfg, con, fams)
        print(f"Submitted batch {bid} with {len(fams)} families.")
        print("Batches usually finish within an hour. Run `fontsearch batch collect` to apply results.")
        return
    if len(fams) > 60 and not a.yes:
        sys.exit(f"{len(fams)} families: use --batch (half price), or add --yes to tag directly.")
    print(f"Tagging {len(fams)} families with {cfg.tag_model}...")
    done, errors = tagger.tag_now(cfg, con, fams, progress=_bar if sys.stderr.isatty() else None)
    print(f"  {done} tagged")
    for e in errors:
        print(f"  ! {e}")
    _after_tagging(con)


def _after_tagging(con):
    if embed.available():
        n = embed.update(con)
        if n:
            print(f"  {n} embeddings updated")
    row = con.execute("SELECT COALESCE(SUM(input_tokens),0), COALESCE(SUM(output_tokens),0) FROM usage_log").fetchone()
    print(f"  Tokens used so far: {row[0]:,} in / {row[1]:,} out")


def cmd_batch(a):
    cfg, con = _open()
    if a.action == "status":
        rows = tagger.batch_status(con)
        if not rows:
            print("No open batches.")
        for r in rows:
            print(f"{r['id']}  {r['status']}  {r['counts']}")
    else:
        done, errors = tagger.batch_collect(cfg, con)
        print(f"{done} families tagged from finished batches.")
        for e in errors:
            print(f"  ! {e}")
        open_ = con.execute("SELECT COUNT(*) FROM batches WHERE status != 'collected'").fetchone()[0]
        if open_:
            print(f"{open_} batch(es) still running; collect again later.")
        _after_tagging(con)


def _filters(a) -> search.Filters:
    return search.Filters(
        variable=True if a.variable else None, italic=True if a.italic else None,
        mono=True if a.mono else None, swedish=True if a.swedish else None, script=a.script,
        min_styles=a.min_styles, min_weight=a.min_weight, max_weight=a.max_weight,
    )


def _print_results(results, as_json: bool):
    if as_json:
        print(json.dumps([r.as_dict() for r in results], indent=2, ensure_ascii=False))
        return
    if not results:
        print("No matches.")
        return
    for i, r in enumerate(results, 1):
        why = ", ".join(r.matched) if r.matched else ""
        print(f"{i:>3}. {r.name}  ({r.style_count} styles)  {('· ' + why) if why else ''}")
        if r.description:
            print(f"     {r.description}")


def cmd_search(a):
    cfg, con = _open()
    results = search.search(con, " ".join(a.query), filters=_filters(a), limit=a.limit)
    _print_results(results, a.json)


def cmd_image(a):
    cfg, con = _open()
    p = Path(a.path).expanduser()
    mt = mimetypes.guess_type(p.name)[0] or "image/png"
    if mt not in ("image/png", "image/jpeg", "image/gif", "image/webp"):
        sys.exit("Use a PNG, JPEG, GIF or WebP image.")
    d = tagger.describe_image(cfg, p.read_bytes(), mt, note=a.note or "", con=con)
    print(f"Reading: {d['reading']}\n")
    facets = {k: d.get(k, []) for k in ("classification", "subclass", "mood", "era", "genre", "features", "extra")}
    text = " ".join(d.get("resembles", []))
    results = search.search(con, text, facets=facets, filters=_filters(a), limit=a.limit, semantic=False)
    _print_results(results, a.json)


def cmd_tags(a):
    """Every searchable tag, with how many fonts carry it."""
    from .vocab import FACETS, SYNONYMS
    cfg, con = _open()
    counts = {(r[0], r[1]): r[2] for r in con.execute(
        "SELECT facet, value, COUNT(DISTINCT family_id) FROM tags WHERE removed = 0 GROUP BY facet, value")}
    for facet, vals in FACETS.items():
        print(f"\n{facet}")
        print("  " + ", ".join(f"{v} ({counts.get((facet, v), 0)})" for v in vals))
    extra = sorted(((v, n) for (f, v), n in counts.items() if f == "extra" and n >= 2), key=lambda x: -x[1])
    if extra:
        print("\nfree-form tags in your library (2+ fonts)")
        print("  " + ", ".join(f"{v} ({n})" for v, n in extra[: a.limit]))
    kws = db.keywords(con)
    if kws:
        print("\nyour keywords")
        for k, v in kws.items():
            print(f"  {k} -> {', '.join(v)}")
    print(f"\n{len(SYNONYMS)} everyday words are also understood (see vocab.py and lexicon.py).")


def cmd_keyword(a):
    """Teach a word for the whole library: fontsearch keyword add chrome-daddy heavy extended sporty."""
    import json as _json
    from .vocab import ALL_VALUES, normalise
    cfg, con = _open()
    if a.action == "list":
        for k, v in db.keywords(con).items():
            print(f"{k} -> {', '.join(v)}")
        return
    word = normalise(a.word or "")
    if not word:
        sys.exit("Give the word.")
    if a.action == "remove":
        con.execute("DELETE FROM keywords WHERE word = ?", (word,))
        con.commit()
        print(f"Removed '{word}'.")
        return
    known = search.build_index(con).known_extra
    vals = [normalise(v) for v in a.values if normalise(v) in ALL_VALUES or normalise(v) in known]
    bad = [v for v in a.values if normalise(v) not in vals]
    if not vals:
        sys.exit("None of those are tags. Run `fontsearch tags` to see them.")
    con.execute("INSERT INTO keywords(word, tag_values) VALUES (?, ?) ON CONFLICT(word) DO UPDATE SET "
                "tag_values = excluded.tag_values", (word, _json.dumps(vals)))
    con.commit()
    print(f"'{word}' now means: {', '.join(vals)}" + (f"  (skipped: {', '.join(bad)})" if bad else ""))


def cmd_vibe(a):
    """Interpret a description with Claude and rank the library for each creative direction."""
    from . import vibe, vibe_session
    cfg, con = _open()
    query = " ".join(a.query)
    st = vibe_session.settings(con)
    if not st["vibe_consent"]:
        print(vibe_session.PRIVACY_NOTICE)
        if a.yes or input("Continue? [y/N] ").strip().lower() == "y":
            vibe_session.update_settings(con, {"vibe_consent": True})
        else:
            sys.exit("Not sent.")
    intent = vibe.detect_intent(query, con=con)
    print(f"Intent: {intent.mode} ({', '.join(intent.reasons) or 'covered by tags'})")
    try:
        s = vibe_session.start(cfg, con, query, _filters(a), regenerate=a.regenerate)
        if a.refine:
            vibe_session.refine(cfg, con, s, a.refine)
    except vibe.VibeError as e:
        sys.exit(f"{e} [{e.code}]")
    out = vibe_session.results(con, s, limit=a.limit)
    if a.json:
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return
    i = out["interpretation"]
    print(f"\n{i['vibe_prompt']}\n" + (f"\n{i['summary']}" if i["summary"] else "") + ("  (cached)" if out["cached"] else ""))
    if out["constraints"]["applied"] or out["constraints"]["unsupported"]:
        print("Requirements: " + "; ".join(out["constraints"]["applied"]) +
              ("  Not checked: " + "; ".join(out["constraints"]["unsupported"]) if out["constraints"]["unsupported"] else ""))
    for d in out["directions"]:
        wants = ", ".join(f"{x['value']} {x['weight']:.1f}" for x in d["attributes"] if x["kind"] == "want")
        avoid = ", ".join(x["value"] for x in d["attributes"] if x["kind"] == "avoid")
        print(f"\n== {d['title']}: {d['description']}\n   wants: {wants}" + (f"\n   avoids: {avoid}" if avoid else ""))
        for n, r in enumerate(d["results"][:8], 1):
            print(f"   {n:>2}. {r['name']}  — {r['why']}")
    if out.get("empty_reason"):
        print("\n" + out["empty_reason"])


def cmd_vibe_bench(a):
    """Benchmark: local intent detection for every query; with --live, Claude's directions too (paid)."""
    from . import vibe, vibe_session
    from .search import build_index
    cfg, con = _open()
    bench = json.loads(Path(a.file).read_text())["queries"] if a.file else \
        json.loads((Path(__file__).resolve().parents[2] / "tests" / "vibe_benchmark.json").read_text())["queries"]
    idx = build_index(con)
    rows, intent_ok = [], 0
    for b in bench:
        i = vibe.detect_intent(b["query"], idx)
        ok = i.mode == b["mode"]
        intent_ok += ok
        rows.append({"query": b["query"], "category": b["category"], "intent": i.mode, "intent_ok": ok})
    print(f"Intent detection: {intent_ok}/{len(bench)} as expected")
    for r in rows:
        if not r["intent_ok"]:
            print(f"  expected other mode: {r['query']}  (got {r['intent']})")
    if not a.live:
        return
    vibe_session.update_settings(con, {"vibe_consent": True})
    live = [b for b in bench if b["mode"] == "vibe"][: a.limit]
    print(f"\nInterpreting {len(live)} queries with {cfg.vibe_model} (one request each, refinements two)...")
    scores = []
    for b in live:
        r = {"query": b["query"] + (f"  → {b['refine']}" if b.get("refine") else ""), "category": b["category"]}
        try:
            s = vibe_session.start(cfg, con, b["query"], search.Filters(), regenerate=a.fresh)
            if b.get("refine"):
                vibe_session.refine(cfg, con, s, b["refine"])
            out = vibe_session.results(con, s)
        except vibe.VibeError as e:
            r["error"] = str(e)
            scores.append(r)
            print(f"  ERROR {b['query']}: {e}")
            continue
        dirs = out["directions"]
        wanted = [{x["value"] for x in d["attributes"] if x["kind"] == "want"} for d in dirs]
        union = set().union(*wanted) if wanted else set()
        sims = [len(x & y) / max(len(x | y), 1) for i, x in enumerate(wanted) for y in wanted[i + 1:]]
        expect = set(b.get("expect", []))
        r.update({
            "directions": [d["title"] for d in dirs],
            "three_directions": len(dirs) == 3,
            "distinct": (max(sims) if sims else 0) < 0.6,
            "max_overlap": round(max(sims), 2) if sims else 0,
            "expected_hit": round(len(union & expect) / max(min(len(expect), 3), 1), 2) if expect else None,
            "avoid_respected": not (set(b.get("avoid", [])) & union),
            "every_direction_has_results": all(d["results"] for d in dirs),
            "results": len(out["results"]),
            "constraints_ok": _bench_constraints(con, out, b.get("constraints")),
        })
        scores.append(r)
        flag = "ok " if r["three_directions"] and r["distinct"] and (r["expected_hit"] or 0) >= 0.66 \
            and r["avoid_respected"] and r["every_direction_has_results"] and r["constraints_ok"] else "?? "
        print(f"  {flag}{r['query'][:70]:<72} {' / '.join(r['directions'])}  hit={r['expected_hit']} overlap={r['max_overlap']}")
    good = [s for s in scores if "error" not in s]
    if good:
        def share(k):
            return sum(1 for s in good if s.get(k)) / len(good)
        print(f"\nthree directions {share('three_directions'):.0%} · distinct {share('distinct'):.0%} · "
              f"avoid respected {share('avoid_respected'):.0%} · every direction has results "
              f"{share('every_direction_has_results'):.0%} · constraints held {share('constraints_ok'):.0%} · "
              f"expected characteristics {sum((s['expected_hit'] or 0) for s in good) / len(good):.0%}")
    if a.report:
        Path(a.report).write_text(json.dumps({"intent": rows, "live": scores}, indent=2, ensure_ascii=False))
        print(f"Report written to {a.report}")


def _bench_constraints(con, out, constraints) -> bool:
    if not constraints:
        return True
    for r in out["results"]:
        if constraints.get("italic") and not r["has_italic"]:
            return False
        if constraints.get("swedish"):
            if not con.execute("SELECT swedish FROM families WHERE id = ?", (r["id"],)).fetchone()[0]:
                return False
        for v in constraints.get("exclude", []):
            if any(v in vals for vals in r["tags"].values()):
                return False
    return True


def cmd_show(a):
    cfg, con = _open()
    fam = _family(con, a.name)
    d = search.family_detail(con, fam["id"])
    print(f"{d['name']}  ({d['style_count']} styles, weights {d['weight_min']}-{d['weight_max']})")
    if d["foundry"]:
        print(f"Foundry: {d['foundry']}")
    if d["axes"]:
        print(f"Variable: {d['axes']}")
    print(f"Scripts: {d['scripts'] or '-'}   åäö: {'yes' if d['swedish'] else 'no'}")
    if d["description"]:
        print(f"\n{d['description']}")
    if d["resembles"]:
        print(f"Resembles: {d['resembles']}")
    print()
    for facet, vals in d["tags"].items():
        print(f"  {facet:<15} {', '.join(vals)}")
    print(f"\nTagged: {d['tagged_at'] or 'not yet'}  {d['tag_model'] or ''}")
    print(f"Specimen: {cfg.specimen_dir / d['specimen'] if d['specimen'] else '-'}")
    print("Files:")
    for s in d["styles"]:
        print(f"  {s['style_name']:<24} {s['path']}")


def _pairs(items):
    out = []
    for it in items or []:
        if ":" not in it:
            sys.exit(f"Use facet:value, e.g. mood:spooky (got '{it}')")
        f, v = it.split(":", 1)
        out.append((f.strip().lower(), v.strip()))
    return out


def cmd_edit(a):
    cfg, con = _open()
    fam = _family(con, a.name)
    search.edit_tags(con, fam["id"], add=_pairs(a.add), remove=_pairs(a.remove))
    print(f"Updated {fam['name']}:")
    for facet, vals in db.active_tags(con, fam["id"]).items():
        print(f"  {facet:<15} {', '.join(vals)}")


def cmd_status(a):
    cfg, con = _open()
    q = lambda sql: con.execute(sql).fetchone()[0]
    print(f"Families: {q('SELECT COUNT(*) FROM families')}  (files: {q('SELECT COUNT(*) FROM styles')})")
    print(f"Tagged:   {q('SELECT COUNT(*) FROM families WHERE tagged_at IS NOT NULL')}")
    print(f"Untagged: {q('SELECT COUNT(*) FROM families WHERE needs_tags = 1')}")
    print(f"Skipped files: {q('SELECT COUNT(*) FROM skipped')}")
    print(f"Embeddings: {q('SELECT COUNT(*) FROM embeddings')}")
    row = con.execute("SELECT COALESCE(SUM(input_tokens),0), COALESCE(SUM(output_tokens),0) FROM usage_log").fetchone()
    print(f"Tokens used: {row[0]:,} in / {row[1]:,} out")
    if a.skipped:
        for r in con.execute("SELECT path, reason FROM skipped"):
            print(f"  {r['path']}: {r['reason']}")


def cmd_export(a):
    cfg, con = _open()
    out = []
    for f in con.execute("SELECT * FROM families WHERE tagged_at IS NOT NULL ORDER BY name"):
        rows = con.execute("SELECT facet, value, rank, source, removed FROM tags WHERE family_id = ?",
                           (f["id"],)).fetchall()
        out.append({"name": f["name"], "description": f["description"], "resembles": f["resembles"],
                    "tagged_at": f["tagged_at"], "tag_model": f["tag_model"],
                    "tags": [dict(r) for r in rows]})
    Path(a.file).write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(f"Exported {len(out)} families to {a.file}")


def cmd_import(a):
    cfg, con = _open()
    data = json.loads(Path(a.file).read_text())
    n = 0
    for item in data:
        fam = con.execute("SELECT id FROM families WHERE key = ?", (scan.family_key(item["name"]),)).fetchone()
        if not fam:
            continue
        con.execute("DELETE FROM tags WHERE family_id = ?", (fam["id"],))
        for t in item["tags"]:
            con.execute("INSERT INTO tags(family_id, facet, value, rank, source, removed) VALUES (?,?,?,?,?,?)",
                        (fam["id"], t["facet"], t["value"], t["rank"], t["source"], t["removed"]))
        con.execute("UPDATE families SET description=?, resembles=?, tagged_at=?, tag_model=?, needs_tags=0 "
                    "WHERE id=?", (item["description"], item["resembles"], item["tagged_at"],
                                   item["tag_model"], fam["id"]))
        con.execute("DELETE FROM embeddings WHERE family_id = ?", (fam["id"],))
        db.refresh_fts(con, fam["id"])
        n += 1
    con.commit()
    print(f"Imported tags for {n} of {len(data)} families.")
    _after_tagging(con)


def _server_file(cfg) -> Path:
    return cfg.home / "server.json"


def _running(cfg) -> str | None:
    """URL of a Font Search server that is already running, if any."""
    import urllib.request
    f = _server_file(cfg)
    if not f.exists():
        return None
    try:
        url = json.loads(f.read_text())["url"]
        with urllib.request.urlopen(url + "/api/meta", timeout=2) as r:
            if r.status == 200:
                return url
    except Exception:
        pass
    return None


def cmd_open(a):
    """Start the app in the background (if needed) and open it in the browser."""
    import subprocess, time, webbrowser
    cfg = config.load()
    url = _running(cfg)
    if url is None:
        log = open(cfg.home / "server.log", "a")
        subprocess.Popen([sys.executable, "-m", "fontsearch.cli", "serve", "--refresh"],
                         stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
        for _ in range(100):
            time.sleep(0.15)
            url = _running(cfg)
            if url:
                break
        else:
            sys.exit(f"Font Search did not start. See {cfg.home / 'server.log'}")
    webbrowser.open(url)
    print(url)


def cmd_stop(a):
    import os, signal
    cfg = config.load()
    f = _server_file(cfg)
    if not f.exists() or _running(cfg) is None:
        print("Font Search is not running.")
        f.unlink(missing_ok=True)
        return
    os.kill(json.loads(f.read_text())["pid"], signal.SIGINT)
    print("Font Search stopped.")


def cmd_check_key(a):
    try:
        tagger.client().models.list(limit=1)
    except tagger.MissingKey as e:
        sys.exit(str(e))
    except Exception as e:
        sys.exit(f"The API key does not work: {e}")
    print("The API key works.")


def cmd_make_icon(a):
    """Write the app icon (used by the installer): the glass icon at large sizes,
    the flat mark at 128 px and below, where glass detail turns to mush."""
    import shutil, subprocess, tempfile
    from PIL import Image
    static = Path(__file__).parent / "static"
    glass = Image.open(static / "icon.png").convert("RGBA")
    flat = Image.open(static / "icon-flat.png").convert("RGBA")
    pick = lambda px: (glass if px >= 256 else flat).resize((px, px), Image.LANCZOS)
    if shutil.which("iconutil"):
        with tempfile.TemporaryDirectory() as tmp:
            iconset = Path(tmp) / "icon.iconset"
            iconset.mkdir()
            for pt in (16, 32, 128, 256, 512):
                pick(pt).save(iconset / f"icon_{pt}x{pt}.png")
                pick(pt * 2).save(iconset / f"icon_{pt}x{pt}@2x.png")
            subprocess.run(["iconutil", "-c", "icns", "-o", a.path, str(iconset)], check=True)
    else:  # not macOS: one image for every size
        glass.save(a.path)
    print(a.path)


def cmd_serve(a):
    import os
    import uvicorn
    from .server import create_app
    import socket
    cfg = config.load()
    port = a.port or cfg.port
    for candidate in range(port, port + 30):
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # same as uvicorn, ignores TIME_WAIT
            try:
                sock.bind(("127.0.0.1", candidate))
            except OSError:
                continue
        port = candidate
        break
    else:
        sys.exit(f"Ports {port}-{port + 29} are all busy; pick one with --port.")
    url = f"http://127.0.0.1:{port}"
    print(f"Font Search running at {url}  (Ctrl-C to stop)", flush=True)
    if a.open:
        import threading, webbrowser
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    _server_file(cfg).write_text(json.dumps({"pid": os.getpid(), "url": url}))
    try:
        uvicorn.run(create_app(cfg, refresh_on_start=a.refresh), host="127.0.0.1", port=port, log_level="warning")
    finally:
        try:
            if json.loads(_server_file(cfg).read_text()).get("pid") == os.getpid():
                _server_file(cfg).unlink()
        except (OSError, ValueError):
            pass


# ---------------------------------------------------------------- parser

def _add_filters(p):
    g = p.add_argument_group("filters")
    g.add_argument("--italic", action="store_true", help="family has italics")
    g.add_argument("--variable", action="store_true", help="variable fonts only")
    g.add_argument("--mono", action="store_true", help="monospaced only")
    g.add_argument("--swedish", action="store_true", help="has å ä ö")
    g.add_argument("--script", help="cyrillic, greek, latin-ext")
    g.add_argument("--min-styles", type=int)
    g.add_argument("--min-weight", type=int, help="reaches at least this weight, e.g. 800")
    g.add_argument("--max-weight", type=int, help="goes down to at least this weight, e.g. 200")
    p.add_argument("-n", "--limit", type=int, default=20)
    p.add_argument("--json", action="store_true")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="fontsearch", description="Search your fonts by mood, genre, era, style or image.")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("setup", help="show data folder, font folders and API key status"); s.set_defaults(fn=cmd_setup)
    s = sub.add_parser("add-folder", help="add font folders to index"); s.add_argument("paths", nargs="+")
    s.set_defaults(fn=cmd_add_folder)
    s = sub.add_parser("scan", help="index font folders and render specimens")
    s.add_argument("--rerender", action="store_true", help="re-render every specimen"); s.set_defaults(fn=cmd_scan)
    s = sub.add_parser("estimate", help="estimate tokens for tagging")
    s.add_argument("--retag", action="store_true"); s.set_defaults(fn=cmd_estimate)
    s = sub.add_parser("tag", help="tag families with Claude")
    s.add_argument("--limit", type=int, help="tag at most N families (good for a first test)")
    s.add_argument("--names", help="comma-separated family names to (re)tag")
    s.add_argument("--retag", action="store_true", help="re-tag already tagged families (manual edits are kept)")
    s.add_argument("--batch", action="store_true", help="use the Batch API (half price, up to 24 h)")
    s.add_argument("--yes", action="store_true", help="tag many families directly without --batch")
    s.set_defaults(fn=cmd_tag)
    s = sub.add_parser("batch", help="check or collect batch tagging jobs")
    s.add_argument("action", choices=["status", "collect"]); s.set_defaults(fn=cmd_batch)
    s = sub.add_parser("search", help="search by words, e.g. fontsearch search spooky victorian -script")
    s.add_argument("query", nargs="*"); _add_filters(s); s.set_defaults(fn=cmd_search)
    s = sub.add_parser("image", help="find fonts that match an image")
    s.add_argument("path"); s.add_argument("--note", help="extra words, e.g. 'for the headline'")
    _add_filters(s); s.set_defaults(fn=cmd_image)
    s = sub.add_parser("show", help="show one family"); s.add_argument("name"); s.set_defaults(fn=cmd_show)
    s = sub.add_parser("tags", help="list every searchable tag with font counts")
    s.add_argument("--limit", type=int, default=150, help="free-form tags to show"); s.set_defaults(fn=cmd_tags)
    s = sub.add_parser("keyword", help="teach a word for the whole library: keyword add <word> <tag> [<tag> ...]")
    s.add_argument("action", choices=["add", "remove", "list"]); s.add_argument("word", nargs="?")
    s.add_argument("values", nargs="*"); s.set_defaults(fn=cmd_keyword)
    s = sub.add_parser("vibe", help="Vibe Search: describe a world, get three creative directions (uses Claude)")
    s.add_argument("query", nargs="+"); s.add_argument("--refine", help="then refine it, e.g. 'make it more expensive'")
    s.add_argument("--regenerate", action="store_true", help="ignore the cache")
    s.add_argument("--yes", action="store_true", help="accept the privacy notice without asking")
    _add_filters(s); s.set_defaults(fn=cmd_vibe)
    s = sub.add_parser("vibe-bench", help="run the Vibe Search benchmark (add --live to call Claude; paid)")
    s.add_argument("--file", help="benchmark JSON (default: tests/vibe_benchmark.json)")
    s.add_argument("--live", action="store_true"); s.add_argument("--limit", type=int, default=100)
    s.add_argument("--fresh", action="store_true", help="bypass the interpretation cache")
    s.add_argument("--report", help="write a JSON report here"); s.set_defaults(fn=cmd_vibe_bench)
    s = sub.add_parser("edit", help="edit tags: fontsearch edit Lobster --add mood:retro --remove era:1950s")
    s.add_argument("name"); s.add_argument("--add", nargs="*"); s.add_argument("--remove", nargs="*")
    s.set_defaults(fn=cmd_edit)
    s = sub.add_parser("status", help="counts and token usage")
    s.add_argument("--skipped", action="store_true", help="list unreadable or duplicate files"); s.set_defaults(fn=cmd_status)
    s = sub.add_parser("export", help="export tags to JSON"); s.add_argument("file"); s.set_defaults(fn=cmd_export)
    s = sub.add_parser("import", help="import tags from JSON"); s.add_argument("file"); s.set_defaults(fn=cmd_import)
    s = sub.add_parser("serve", help="start the web app")
    s.add_argument("--port", type=int); s.add_argument("--open", action="store_true", help="open the browser")
    s.add_argument("--refresh", action="store_true", help="look for new fonts and describe them on start")
    s.set_defaults(fn=cmd_serve)
    s = sub.add_parser("open", help="start the app in the background and open it in the browser")
    s.set_defaults(fn=cmd_open)
    s = sub.add_parser("stop", help="stop the app"); s.set_defaults(fn=cmd_stop)
    s = sub.add_parser("check-key", help="test the API key with one free API call"); s.set_defaults(fn=cmd_check_key)
    s = sub.add_parser("make-icon", help=argparse.SUPPRESS); s.add_argument("path"); s.set_defaults(fn=cmd_make_icon)
    return p


def main(argv: list[str] | None = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "search":
        # `fontsearch search elegant -script`: a "-word" is an exclusion, not an option
        argv = [NEG + a[1:] if re.fullmatch(r"-[^\W\d][\w-]+", a) else a for a in argv]
    args = build_parser().parse_args(argv)
    if getattr(args, "query", None):
        args.query = ["-" + q[1:] if q.startswith(NEG) else q for q in args.query]
    args.fn(args)


NEG = "\u2212"  # placeholder while argparse runs


if __name__ == "__main__":
    main()
