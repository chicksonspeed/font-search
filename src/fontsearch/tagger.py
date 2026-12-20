"""Tag font families with Claude's vision, and read reference images at query time.

Two ways to tag:
  * `tag_now`        - direct calls, a few in parallel. Good for the spike and for a handful of new fonts.
  * `batch_submit` / `batch_collect` - the Message Batches API, half price, for the whole library.

The API key is read from the ANTHROPIC_API_KEY environment variable or, on macOS,
from the Keychain item "font-search-anthropic" (see README).
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import os
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .config import Config
from . import db
from .vocab import FACETS

KEYCHAIN_SERVICE = "font-search-anthropic"

SYSTEM = (
    "You are a senior type designer cataloguing a font library so it can be searched by mood, "
    "genre, era and style. Describe what the letterforms actually look like and evoke. "
    "Use only the allowed values for each facet, strongest first. Be decisive but honest: "
    "leave a facet short rather than padding it."
)

TAG_TOOL = {
    "name": "record_font_tags",
    "description": "Record searchable tags for one font family.",
    "input_schema": {
        "type": "object",
        "properties": {
            "classification": {"type": "array", "items": {"type": "string", "enum": FACETS["classification"]},
                               "minItems": 1, "maxItems": 2, "description": "Main category, strongest first."},
            "subclass": {"type": "array", "items": {"type": "string", "enum": FACETS["subclass"]}, "maxItems": 3},
            "mood": {"type": "array", "items": {"type": "string", "enum": FACETS["mood"]},
                     "minItems": 1, "maxItems": 5},
            "era": {"type": "array", "items": {"type": "string", "enum": FACETS["era"]}, "maxItems": 3,
                    "description": "Eras the design evokes. 'timeless' or 'contemporary' if it evokes none."},
            "genre": {"type": "array", "items": {"type": "string", "enum": FACETS["genre"]}, "maxItems": 6,
                      "description": "Genres and uses it would suit."},
            "features": {"type": "array", "items": {"type": "string", "enum": FACETS["features"]}, "maxItems": 6},
            "extra": {"type": "array", "items": {"type": "string"}, "maxItems": 6,
                      "description": "Up to 6 more lowercase search words not covered above, e.g. 'bauhaus', 'stamp', 'neon sign'."},
            "description": {"type": "string",
                            "description": "One sentence (max 30 words) describing the look and feel."},
            "resembles": {"type": "array", "items": {"type": "string"}, "maxItems": 4,
                          "description": "Well-known typefaces it looks close to. Empty if none."},
            "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        },
        "required": ["classification", "mood", "era", "genre", "features", "description", "confidence"],
    },
}

IMAGE_TOOL = {
    "name": "describe_type_need",
    "description": "Describe the typography an image uses or calls for, as search terms.",
    "input_schema": {
        "type": "object",
        "properties": {
            "reading": {"type": "string",
                        "description": "One or two sentences: what type is in the image, or what type would suit it."},
            **{k: v for k, v in TAG_TOOL["input_schema"]["properties"].items()
               if k in ("classification", "subclass", "mood", "era", "genre", "features", "extra")},
            "resembles": TAG_TOOL["input_schema"]["properties"]["resembles"],
        },
        "required": ["reading", "classification", "mood"],
    },
}


# ---------------------------------------------------------------- API key

class MissingKey(RuntimeError):
    pass


_KEY: str | None = None


def api_key() -> str:
    global _KEY
    if _KEY:
        return _KEY
    key = os.environ.get("ANTHROPIC_API_KEY")
    if key:
        _KEY = key
        return key
    # The Mac app passes the key in the environment and asks us not to touch the Keychain,
    # which would show a permission prompt for a key the app itself stored.
    if sys.platform == "darwin" and not os.environ.get("FONTSEARCH_NO_KEYCHAIN"):
        try:
            out = subprocess.run(
                ["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-w"],
                capture_output=True, text=True, timeout=10,
            )
            if out.returncode == 0 and out.stdout.strip():
                _KEY = out.stdout.strip()
                return _KEY
        except (OSError, subprocess.TimeoutExpired):
            pass
    raise MissingKey(
        "No Anthropic API key found. Store one with:\n"
        f'  security add-generic-password -a "$USER" -s {KEYCHAIN_SERVICE} -w\n'
        "or set ANTHROPIC_API_KEY."
    )


def client():
    import anthropic
    return anthropic.Anthropic(api_key=api_key())


def set_key(key: str) -> None:
    """Check a key with one free API call, then use it for this run. Raises on a bad key."""
    global _KEY
    import anthropic
    key = key.strip()
    if not key:
        raise MissingKey("The API key is empty.")
    anthropic.Anthropic(api_key=key).models.list(limit=1)
    _KEY = key


# ---------------------------------------------------------------- requests

def _facts(fam: sqlite3.Row) -> str:
    bits = [f"Family name: {fam['name']}"]
    if fam["foundry"]:
        bits.append(f"Foundry: {fam['foundry']}")
    bits.append(f"Styles: {fam['style_count']}, weights {fam['weight_min']}-{fam['weight_max']}")
    if fam["is_variable"]:
        bits.append(f"Variable font axes: {fam['axes']}")
    if fam["has_italic"]:
        bits.append("Has italics")
    if fam["is_mono"]:
        bits.append("Monospaced")
    if fam["is_symbol"]:
        bits.append("Symbol/dingbat font (few or no letters)")
    if fam["scripts"]:
        bits.append(f"Scripts: {fam['scripts']}")
    return "\n".join(bits)


def build_params(cfg: Config, fam: sqlite3.Row) -> dict:
    content: list[dict] = []
    spec = cfg.specimen_dir / fam["specimen"] if fam["specimen"] else None
    if spec and spec.exists():
        content.append({
            "type": "image",
            "source": {"type": "base64", "media_type": "image/png",
                       "data": base64.standard_b64encode(spec.read_bytes()).decode()},
        })
        lead = "This is a specimen of one font family from the library."
    else:
        lead = "No specimen could be rendered for this family; tag it from its name and facts."
    content.append({
        "type": "text",
        "text": f"{lead}\n\n{_facts(fam)}\n\nAnswer only by calling record_font_tags. "
                "Judge from the letterforms; the name is only a hint.\n"
                "- 'Hamburgefonstiv' and the pangram are standard test strings, not font names.\n"
                "- 'resembles' lists real, published typefaces other than this family; leave it empty when unsure.\n"
                "- Free demo fonts often show logos or boxes in place of some glyphs; ignore those.\n"
                "- Don't repeat the facts above (variable, italics, scripts, demo) as extra tags.",
    })
    return {
        "model": cfg.tag_model,
        "max_tokens": 1024,
        "system": SYSTEM,
        "tools": [TAG_TOOL],
        "tool_choice": _tool_choice(cfg.tag_model, TAG_TOOL["name"]),
        "messages": [{"role": "user", "content": content}],
    }


def _tool_choice(model: str, tool: str) -> dict:
    """Haiku accepts a forced tool; some newer models only accept "auto", so ask in the prompt instead."""
    if "haiku" in model:
        return {"type": "tool", "name": tool}
    return {"type": "auto"}


def _create(cl, **params):
    """messages.create, falling back to tool_choice=auto if the model refuses a forced tool."""
    import anthropic
    try:
        return cl.messages.create(**params)
    except anthropic.BadRequestError as exc:
        if "tool_choice" not in str(exc) or params.get("tool_choice", {}).get("type") == "auto":
            raise
        return cl.messages.create(**{**params, "tool_choice": {"type": "auto"}})


def _tool_input(message) -> dict | None:
    for block in message.content:
        if getattr(block, "type", None) == "tool_use":
            return dict(block.input)
    return None


_META_WORDS = {"italic", "italics", "variable", "variable font", "cyrillic", "greek", "latin", "demo",
               "free", "font", "typeface", "regular", "bold"}


def _clean(result: dict, family_name: str = "") -> dict:
    """Drop anything outside the vocabulary; move it to 'extra' instead of losing it."""
    out: dict = {"extra": []}
    for facet, allowed in FACETS.items():
        vals = []
        for v in result.get(facet) or []:
            v = str(v).strip().lower()
            if v in allowed:
                if v not in vals:
                    vals.append(v)
            elif v:
                out["extra"].append(v)
        out[facet] = vals
    for v in result.get("extra") or []:
        v = str(v).strip().lower()
        if v and v not in out["extra"]:
            out["extra"].append(v)
    used = {v for f in FACETS for v in out[f]}
    out["extra"] = [v for v in out["extra"] if v not in used and v not in _META_WORDS][:8]
    desc = str(result.get("description") or "").strip()
    out["description"] = "" if desc in ("[]", "{}", "null", "None") else desc
    own = family_name.lower().strip()
    out["resembles"] = [
        r for r in (str(x).strip() for x in (result.get("resembles") or []))
        if r and "hamburgefon" not in r.lower() and r.lower() != own
    ][:4]
    out["confidence"] = result.get("confidence") or "medium"
    return out


def apply_result(con: sqlite3.Connection, fam_id: int, result: dict, model: str) -> None:
    name = (con.execute("SELECT name FROM families WHERE id = ?", (fam_id,)).fetchone() or {"name": ""})["name"]
    r = _clean(result, name)
    con.execute("DELETE FROM tags WHERE family_id = ? AND source = 'ai'", (fam_id,))
    for facet in list(FACETS) + ["extra"]:
        for rank, value in enumerate(r.get(facet, [])):
            # INSERT OR IGNORE keeps manual rows (including manual removals) untouched
            con.execute(
                "INSERT OR IGNORE INTO tags(family_id, facet, value, rank, source) VALUES (?, ?, ?, ?, 'ai')",
                (fam_id, facet, value, rank),
            )
    con.execute(
        """UPDATE families SET description = ?, resembles = ?, tagged_at = ?, tag_model = ?, needs_tags = 0
           WHERE id = ?""",
        (r["description"], ", ".join(r["resembles"]), dt.datetime.now().isoformat(timespec="seconds"),
         f"{model} ({r['confidence']})", fam_id),
    )
    con.execute("DELETE FROM embeddings WHERE family_id = ?", (fam_id,))
    db.refresh_fts(con, fam_id)


def _log(con, kind: str, model: str, usage, note: str = "") -> None:
    con.execute(
        "INSERT INTO usage_log(kind, model, input_tokens, output_tokens, note) VALUES (?, ?, ?, ?, ?)",
        (kind, model, getattr(usage, "input_tokens", 0), getattr(usage, "output_tokens", 0), note),
    )


def pending(con: sqlite3.Connection, limit: int | None = None, retag: bool = False,
            names: list[str] | None = None) -> list[sqlite3.Row]:
    sql = "SELECT * FROM families WHERE needs_specimen = 0"
    args: list = []
    if names:
        sql += " AND (" + " OR ".join("name LIKE ?" for _ in names) + ")"
        args += [f"%{n}%" for n in names]
    elif not retag:
        sql += " AND needs_tags = 1"
    sql += " ORDER BY name"
    if limit:
        sql += f" LIMIT {int(limit)}"
    return con.execute(sql, args).fetchall()


# ---------------------------------------------------------------- direct calls

def tag_now(cfg: Config, con: sqlite3.Connection, fams: list[sqlite3.Row], workers: int = 4,
            progress=None) -> tuple[int, list[str]]:
    cl = client()
    errors: list[str] = []
    done = 0

    def one(fam):
        msg = _create(cl, **build_params(cfg, fam))
        return fam, msg

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(one, f) for f in fams]
        for n, fut in enumerate(as_completed(futs), 1):
            try:
                fam, msg = fut.result()
            except Exception as exc:
                errors.append(f"{type(exc).__name__}: {exc}")
                continue
            res = _tool_input(msg)
            _log(con, "tag", cfg.tag_model, msg.usage, fam["name"])
            if res is None:
                errors.append(f"{fam['name']}: no tool output")
                continue
            apply_result(con, fam["id"], res, cfg.tag_model)
            con.commit()
            done += 1
            if progress:
                progress(n, len(fams), fam["name"])
    return done, errors


# ---------------------------------------------------------------- batches

def batch_submit(cfg: Config, con: sqlite3.Connection, fams: list[sqlite3.Row]) -> str:
    cl = client()
    reqs = [{"custom_id": f"fam-{f['id']}", "params": build_params(cfg, f)} for f in fams]
    batch = cl.messages.batches.create(requests=reqs)
    con.execute("INSERT INTO batches(id, status, family_ids) VALUES (?, ?, ?)",
                (batch.id, batch.processing_status, json.dumps([f["id"] for f in fams])))
    con.commit()
    return batch.id


def batch_status(con: sqlite3.Connection) -> list[dict]:
    cl = client()
    out = []
    for row in con.execute("SELECT * FROM batches WHERE status != 'collected' ORDER BY created_at"):
        b = cl.messages.batches.retrieve(row["id"])
        con.execute("UPDATE batches SET status = ? WHERE id = ?", (b.processing_status, row["id"]))
        out.append({"id": b.id, "status": b.processing_status, "counts": b.request_counts.model_dump()})
    con.commit()
    return out


def batch_collect(cfg: Config, con: sqlite3.Connection) -> tuple[int, list[str]]:
    cl = client()
    done, errors = 0, []
    for row in con.execute("SELECT * FROM batches WHERE status != 'collected'").fetchall():
        b = cl.messages.batches.retrieve(row["id"])
        if b.processing_status != "ended":
            con.execute("UPDATE batches SET status = ? WHERE id = ?", (b.processing_status, row["id"]))
            continue
        for item in cl.messages.batches.results(row["id"]):
            fam_id = int(item.custom_id.split("-", 1)[1])
            if item.result.type != "succeeded":
                errors.append(f"family {fam_id}: {item.result.type}")
                continue
            msg = item.result.message
            _log(con, "tag-batch", msg.model, msg.usage, str(fam_id))
            res = _tool_input(msg)
            if res is None or not con.execute("SELECT 1 FROM families WHERE id = ?", (fam_id,)).fetchone():
                errors.append(f"family {fam_id}: no usable output")
                continue
            apply_result(con, fam_id, res, msg.model)
            done += 1
        con.execute("UPDATE batches SET status = 'collected' WHERE id = ?", (row["id"],))
        con.commit()
    return done, errors


# ---------------------------------------------------------------- image queries

def describe_image(cfg: Config, data: bytes, media_type: str, note: str = "",
                   con: sqlite3.Connection | None = None) -> dict:
    cl = client()
    text = ("Look at this image. If it contains lettering, describe that lettering's style. "
            "Otherwise describe the typography that would suit it. Answer only by calling describe_type_need.")
    if note:
        text += f"\n\nThe user adds: {note}"
    msg = _create(
        cl,
        model=cfg.image_model,
        max_tokens=2048,
        system=SYSTEM,
        tools=[IMAGE_TOOL],
        tool_choice=_tool_choice(cfg.image_model, IMAGE_TOOL["name"]),
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": media_type,
                                         "data": base64.standard_b64encode(data).decode()}},
            {"type": "text", "text": text},
        ]}],
    )
    if con is not None:
        _log(con, "image-query", cfg.image_model, msg.usage)
        con.commit()
    res = _tool_input(msg)
    if res is None:
        raise RuntimeError("The model didn't return search terms for this image. Try again.")
    cleaned = _clean(res)
    cleaned["reading"] = res.get("reading", "")
    return cleaned


def estimate(cfg: Config, fams: list[sqlite3.Row]) -> dict:
    """Rough token estimate without calling the API: image tokens ~ width*height/750."""
    from PIL import Image
    img_tokens = 0
    for f in fams:
        p = cfg.specimen_dir / f["specimen"] if f["specimen"] else None
        if p and p.exists():
            with Image.open(p) as im:
                img_tokens += im.width * im.height // 750
    prompt_tokens = len(json.dumps(TAG_TOOL)) // 3 + 250  # schema + system + facts, roughly
    return {
        "families": len(fams),
        "input_tokens": img_tokens + prompt_tokens * len(fams),
        "output_tokens": 220 * len(fams),
    }
