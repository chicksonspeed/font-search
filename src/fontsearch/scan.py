"""Find font files, read their metadata with fontTools, and group them into families.

Re-runs are incremental: files whose size and mtime are unchanged are skipped,
and only families whose set of styles changed get a new specimen and new tags.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import logging

from fontTools.ttLib import TTCollection, TTFont, TTLibError

logging.getLogger("fontTools").setLevel(logging.ERROR)  # odd timestamps etc. are harmless

from .config import FONT_EXTS, Config
from . import db

SWEDISH = set("åäöÅÄÖ")
LATIN_EXT = set("éèüñçßøæłšžőąęčřůÿ")
CYRILLIC = set("абвгдежзийклмнопрстуфхцчшщъыьэюя")
GREEK = set("αβγδεζηθικλμνξοπρστυφχψω")
LOWER = set("abcdefghijklmnopqrstuvwxyz")
UPPER = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ")


@dataclass
class FaceInfo:
    path: str
    face_index: int
    family: str
    style_name: str
    full_name: str
    ps_name: str
    foundry: str | None
    designer: str | None
    weight: int
    width_class: int
    italic: bool
    is_mono: bool
    is_variable: bool
    axes: dict[str, tuple[float, float]]
    cmap: set[int]
    glyph_count: int


def iter_font_files(dirs: list[Path]) -> Iterator[Path]:
    seen: set[Path] = set()
    for d in dirs:
        if not d.exists():
            continue
        for p in sorted(d.rglob("*")):
            if p.suffix.lower() in FONT_EXTS and p.is_file() and not p.name.startswith("._"):
                rp = p.resolve()
                if rp not in seen:
                    seen.add(rp)
                    yield p


def _name(font: TTFont, *ids: int) -> str | None:
    table = font.get("name")
    if table is None:
        return None
    for nid in ids:
        rec = table.getDebugName(nid)
        if rec:
            return rec.strip()
    return None


def family_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def read_face(path: Path, font: TTFont, face_index: int) -> FaceInfo:
    family = _name(font, 16, 1) or path.stem
    style = _name(font, 17, 2) or "Regular"
    os2 = font.get("OS/2")
    head = font.get("head")
    post = font.get("post")
    weight = getattr(os2, "usWeightClass", 400) if os2 else 400
    width_class = getattr(os2, "usWidthClass", 5) if os2 else 5
    italic = False
    if os2 is not None and getattr(os2, "fsSelection", 0) & 1:
        italic = True
    if head is not None and head.macStyle & 2:
        italic = True
    if "italic" in style.lower() or "oblique" in style.lower():
        italic = True
    axes: dict[str, tuple[float, float]] = {}
    if "fvar" in font:
        for ax in font["fvar"].axes:
            axes[ax.axisTag] = (ax.minValue, ax.maxValue)
    cmap = set(font.getBestCmap() or {})
    if not cmap and "cmap" in font:  # symbol fonts sometimes only have a (3,0) table
        for t in font["cmap"].tables:
            cmap.update(t.cmap.keys())
    return FaceInfo(
        path=str(path),
        face_index=face_index,
        family=family,
        style_name=style,
        full_name=_name(font, 4) or f"{family} {style}",
        ps_name=_name(font, 6) or "",
        foundry=_name(font, 8),
        designer=_name(font, 9),
        weight=int(weight) if weight else 400,
        width_class=int(width_class) if width_class else 5,
        italic=italic,
        is_mono=bool(post and getattr(post, "isFixedPitch", 0)),
        is_variable=bool(axes),
        axes=axes,
        cmap=cmap,
        glyph_count=len(font.getGlyphOrder()),
    )


def read_file(path: Path) -> list[FaceInfo]:
    suffix = path.suffix.lower()
    if suffix in (".ttc", ".otc"):
        coll = TTCollection(str(path), lazy=True)
        try:
            return [read_face(path, f, i) for i, f in enumerate(coll.fonts)]
        finally:
            coll.close()
    font = TTFont(str(path), lazy=True)
    try:
        return [read_face(path, font, 0)]
    finally:
        font.close()


def sha1(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _coverage(cmap: set[int]) -> dict:
    chars = {chr(c) for c in cmap if c < 0x110000}
    scripts = []
    if len(chars & (LOWER | UPPER)) >= 40:
        scripts.append("latin")
    if len(chars & LATIN_EXT) >= 12:
        scripts.append("latin-ext")
    if len(chars & CYRILLIC) >= 25:
        scripts.append("cyrillic")
    if len(chars & GREEK) >= 20:
        scripts.append("greek")
    return {
        "scripts": " ".join(scripts),
        "swedish": SWEDISH <= chars,
        # Caps-only fonts often still map a-z to cap glyphs; the vision model tags "caps-only".
        "has_lowercase": len(chars & LOWER) >= 20,
        "is_symbol": len(chars & (LOWER | UPPER)) < 20,
    }


@dataclass
class ScanReport:
    files_seen: int = 0
    files_new_or_changed: int = 0
    files_removed: int = 0
    files_skipped: int = 0
    duplicates: int = 0
    families_changed: int = 0
    families_total: int = 0


def scan(cfg: Config, con: sqlite3.Connection, progress=None) -> ScanReport:
    rep = ScanReport()
    known = {
        (r["path"], r["face_index"]): r
        for r in con.execute("SELECT id, path, face_index, size, mtime, family_id, sha1 FROM styles")
    }
    seen_keys: set[tuple[str, int]] = set()
    changed_families: set[int] = set()
    hashes = {r["sha1"]: r["path"] for r in known.values() if r["sha1"]}

    files = list(iter_font_files(cfg.font_dirs))
    for n, path in enumerate(files, 1):
        if progress:
            progress(n, len(files), path)
        rep.files_seen += 1
        st = path.stat()
        spath = str(path)
        old = known.get((spath, 0))
        if old is not None and old["size"] == st.st_size and abs(old["mtime"] - st.st_mtime) < 1e-3:
            # unchanged; keep every face of this file
            for k in known:
                if k[0] == spath:
                    seen_keys.add(k)
            continue
        skipped = con.execute("SELECT mtime FROM skipped WHERE path = ?", (spath,)).fetchone()
        if skipped is not None and abs(skipped["mtime"] - st.st_mtime) < 1e-3:
            rep.files_skipped += 1
            continue

        digest = sha1(path)
        if digest in hashes and hashes[digest] != spath and Path(hashes[digest]).exists():
            rep.duplicates += 1
            con.execute(
                "INSERT OR REPLACE INTO skipped(path, reason, mtime) VALUES (?, ?, ?)",
                (spath, f"duplicate of {hashes[digest]}", st.st_mtime),
            )
            continue
        try:
            faces = read_file(path)
        except (TTLibError, Exception) as exc:  # broken or unsupported file
            rep.files_skipped += 1
            con.execute(
                "INSERT OR REPLACE INTO skipped(path, reason, mtime) VALUES (?, ?, ?)",
                (spath, f"{type(exc).__name__}: {exc}"[:300], st.st_mtime),
            )
            continue
        hashes[digest] = spath
        rep.files_new_or_changed += 1
        con.execute("DELETE FROM skipped WHERE path = ?", (spath,))
        for face in faces:
            key = (spath, face.face_index)
            seen_keys.add(key)
            fam_id = _upsert_family(con, face)
            cov = _coverage(face.cmap)
            changed_families.add(fam_id)
            if key in known and known[key]["family_id"] != fam_id:
                changed_families.add(known[key]["family_id"])
            con.execute(
                """INSERT INTO styles(family_id, path, face_index, ps_name, full_name, style_name,
                       weight, width_class, italic, is_variable, is_mono, has_lowercase, is_symbol,
                       scripts, swedish, glyph_count, axes, sha1, size, mtime)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(path, face_index) DO UPDATE SET
                       family_id=excluded.family_id, ps_name=excluded.ps_name, full_name=excluded.full_name,
                       style_name=excluded.style_name, weight=excluded.weight, width_class=excluded.width_class,
                       italic=excluded.italic, is_variable=excluded.is_variable, is_mono=excluded.is_mono,
                       has_lowercase=excluded.has_lowercase, is_symbol=excluded.is_symbol,
                       scripts=excluded.scripts, swedish=excluded.swedish, glyph_count=excluded.glyph_count,
                       axes=excluded.axes, sha1=excluded.sha1,
                       size=excluded.size, mtime=excluded.mtime""",
                (fam_id, spath, face.face_index, face.ps_name, face.full_name, face.style_name,
                 face.weight, face.width_class, int(face.italic), int(face.is_variable), int(face.is_mono),
                 int(cov["has_lowercase"]), int(cov["is_symbol"]), cov["scripts"], int(cov["swedish"]),
                 face.glyph_count, json.dumps(face.axes), digest, st.st_size, st.st_mtime),
            )

    # files that disappeared
    for key, row in known.items():
        if key not in seen_keys:
            con.execute("DELETE FROM styles WHERE id = ?", (row["id"],))
            changed_families.add(row["family_id"])
            rep.files_removed += 1

    for fam_id in changed_families:
        _recompute_family(con, fam_id)
    con.execute("DELETE FROM families WHERE id NOT IN (SELECT DISTINCT family_id FROM styles)")
    con.execute("DELETE FROM fts WHERE rowid NOT IN (SELECT id FROM families)")
    rep.families_changed = len([f for f in changed_families if _exists(con, f)])
    rep.families_total = con.execute("SELECT COUNT(*) FROM families").fetchone()[0]
    con.commit()
    return rep


def _exists(con, fam_id) -> bool:
    return con.execute("SELECT 1 FROM families WHERE id = ?", (fam_id,)).fetchone() is not None


def _upsert_family(con: sqlite3.Connection, face: FaceInfo) -> int:
    key = family_key(face.family)
    row = con.execute("SELECT id FROM families WHERE key = ?", (key,)).fetchone()
    if row:
        return row["id"]
    cur = con.execute(
        "INSERT INTO families(key, name, foundry, designer) VALUES (?, ?, ?, ?)",
        (key, face.family, face.foundry, face.designer),
    )
    return cur.lastrowid


def _recompute_family(con: sqlite3.Connection, fam_id: int) -> None:
    styles = con.execute("SELECT * FROM styles WHERE family_id = ?", (fam_id,)).fetchall()
    if not styles:
        return
    weights = [s["weight"] or 400 for s in styles]
    wmin, wmax = min(weights), max(weights)
    axes: dict[str, list[float]] = {}
    for s in styles:
        for tag, (lo, hi) in json.loads(s["axes"] or "{}").items():
            cur = axes.setdefault(tag, [lo, hi])
            cur[0], cur[1] = min(cur[0], lo), max(cur[1], hi)
    if "wght" in axes:
        wmin, wmax = min(wmin, int(axes["wght"][0])), max(wmax, int(axes["wght"][1]))
    axes_txt = ", ".join(f"{t} {lo:g}-{hi:g}" for t, (lo, hi) in sorted(axes.items())) or None
    scripts = sorted({sc for s in styles for sc in (s["scripts"] or "").split()})
    regular = min(styles, key=lambda s: (s["italic"], abs((s["weight"] or 400) - 400)))
    con.execute(
        """UPDATE families SET needs_specimen = 1, needs_tags = 1, style_count = ?, is_variable = ?,
               axes = ?, weight_min = ?, weight_max = ?, width_class = ?, has_italic = ?, is_mono = ?,
               has_lowercase = ?, is_symbol = ?, glyph_count = ?, scripts = ?, swedish = ?
           WHERE id = ?""",
        (len(styles), int(bool(axes)), axes_txt, wmin, wmax, regular["width_class"],
         int(any(s["italic"] for s in styles)), int(all(s["is_mono"] for s in styles)),
         int(any(s["has_lowercase"] for s in styles)), int(all(s["is_symbol"] for s in styles)),
         max(s["glyph_count"] or 0 for s in styles), " ".join(scripts),
         int(any(s["swedish"] for s in styles)), fam_id),
    )
    db.refresh_fts(con, fam_id)
