"""Render one specimen PNG per family. The same image is what the vision model tags."""

from __future__ import annotations

import io
import json
import sqlite3
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

from .config import Config

WIDTH = 1200
MARGIN = 36
INK = 0
GREY = 120

LINES = [
    ("Hamburgefonstiv", 104),
    ("ABCDEFGHIJKLMNOPQRSTUVWXYZ", 54),
    ("abcdefghijklmnopqrstuvwxyz", 54),
    ("0123456789 &?!@$%#() åäö ÅÄÖ", 46),
]


def _label_font(size: int = 17) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # very old Pillow
        return ImageFont.load_default()


def _load(path: str, face_index: int, size: int) -> ImageFont.FreeTypeFont:
    suffix = Path(path).suffix.lower()
    if suffix in (".woff", ".woff2"):
        # FreeType builds often lack WOFF2; decompress to plain sfnt in memory.
        f = TTFont(path)
        f.flavor = None
        buf = io.BytesIO()
        f.save(buf)
        buf.seek(0)
        return ImageFont.truetype(buf, size)
    return ImageFont.truetype(path, size, index=face_index)


def _cmap(path: str, face_index: int) -> set[int]:
    f = TTFont(path, fontNumber=face_index, lazy=True)
    try:
        cm = set(f.getBestCmap() or {})
        if not cm and "cmap" in f:
            for t in f["cmap"].tables:
                cm.update(t.cmap.keys())
        return cm
    finally:
        f.close()


def _supported(text: str, cmap: set[int]) -> str:
    return "".join(ch for ch in text if ch == " " or ord(ch) in cmap).strip()


class _Canvas:
    def __init__(self) -> None:
        self.img = Image.new("L", (WIDTH, 4000), 255)
        self.draw = ImageDraw.Draw(self.img)
        self.y = MARGIN

    def label(self, text: str) -> None:
        f = _label_font()
        self.draw.text((MARGIN, self.y), text, font=f, fill=GREY)
        self.y += 26

    def line(self, text: str, path: str, face_index: int, size: int, axes: dict | None = None) -> None:
        if not text:
            return
        font = _load(path, face_index, size)
        if axes:
            try:
                font.set_variation_by_axes([axes[a] for a in axes])
            except Exception:
                pass
        # shrink to fit the width
        x0, y0, x1, y1 = font.getbbox(text)
        avail = WIDTH - 2 * MARGIN
        if x1 - x0 > avail:
            size = max(14, int(size * avail / (x1 - x0)))
            font = _load(path, face_index, size)
            if axes:
                try:
                    font.set_variation_by_axes([axes[a] for a in axes])
                except Exception:
                    pass
            x0, y0, x1, y1 = font.getbbox(text)
        h = max(y1, size) - min(y0, 0)
        if self.y + h + MARGIN > self.img.height:
            return
        self.draw.text((MARGIN - x0, self.y - min(y0, 0)), text, font=font, fill=INK)
        self.y += int(h + size * 0.28)

    def gap(self, px: int = 14) -> None:
        self.y += px

    def rule(self) -> None:
        self.draw.line((MARGIN, self.y, WIDTH - MARGIN, self.y), fill=215, width=1)
        self.y += 18

    def finish(self) -> Image.Image:
        return self.img.crop((0, 0, WIDTH, min(self.img.height, self.y + MARGIN - 10)))


def _variation(axes_json: str | None, which: str) -> dict | None:
    axes = json.loads(axes_json or "{}")
    if "wght" not in axes:
        return None
    # Keep every axis at its default (midpoint is a safe guess) and move only weight.
    vals = {}
    for tag, (lo, hi) in axes.items():
        if tag == "wght":
            vals[tag] = {"min": lo, "max": hi, "regular": min(max(400, lo), hi)}[which]
        else:
            vals[tag] = lo if tag != "wdth" else min(max(100, lo), hi)
    return vals


def render_family(con: sqlite3.Connection, fam: sqlite3.Row, preview_text: str) -> Image.Image:
    styles = con.execute(
        "SELECT * FROM styles WHERE family_id = ? ORDER BY italic, weight", (fam["id"],)
    ).fetchall()
    regular = min(styles, key=lambda s: (s["italic"], abs((s["weight"] or 400) - 400)))
    cmap = _cmap(regular["path"], regular["face_index"])
    c = _Canvas()

    if fam["is_symbol"]:
        glyphs = [chr(cp) for cp in sorted(cmap) if cp > 32 and chr(cp).isprintable()][:60]
        c.label(f"{regular['style_name']} · symbol / dingbat font")
        for i in range(0, len(glyphs), 15):
            c.line(" ".join(glyphs[i:i + 15]), regular["path"], regular["face_index"], 60)
        return c.finish()

    var_reg = _variation(regular["axes"], "regular") if regular["is_variable"] else None
    c.label("Regular (variable font)" if var_reg else regular["style_name"])
    for text, size in LINES:
        c.line(_supported(text, cmap), regular["path"], regular["face_index"], size, var_reg)
    c.line(_supported(preview_text, cmap), regular["path"], regular["face_index"], 40, var_reg)

    # Extra styles: lightest, heaviest and an italic, so the model sees the family's range.
    extras: list[tuple[str, sqlite3.Row, dict | None]] = []
    if regular["is_variable"] and _variation(regular["axes"], "min"):
        extras.append(("lightest weight", regular, _variation(regular["axes"], "min")))
        extras.append(("heaviest weight", regular, _variation(regular["axes"], "max")))
    else:
        uprights = [s for s in styles if not s["italic"]] or styles
        light = min(uprights, key=lambda s: s["weight"] or 400)
        heavy = max(uprights, key=lambda s: s["weight"] or 400)
        if light["id"] != regular["id"]:
            extras.append((light["style_name"], light, None))
        if heavy["id"] not in (regular["id"], light["id"]):
            extras.append((heavy["style_name"], heavy, None))
    italics = [s for s in styles if s["italic"]]
    if italics:
        it = min(italics, key=lambda s: abs((s["weight"] or 400) - 400))
        extras.append((it["style_name"], it, _variation(it["axes"], "regular") if it["is_variable"] else None))

    if extras:
        c.gap(6)
        c.rule()
    for label, style, var in extras[:3]:
        c.label(label)
        c.line(_supported("Hamburgefonstiv Quick 1984", cmap), style["path"], style["face_index"], 56, var)
    return c.finish()


def render_pending(cfg: Config, con: sqlite3.Connection, force: bool = False, progress=None) -> tuple[int, list[str]]:
    where = "" if force else "WHERE needs_specimen = 1"
    fams = con.execute(f"SELECT * FROM families {where} ORDER BY name").fetchall()
    errors: list[str] = []
    done = 0
    for n, fam in enumerate(fams, 1):
        if progress:
            progress(n, len(fams), fam["name"])
        out = cfg.specimen_dir / f"{fam['id']}.png"
        try:
            img = render_family(con, fam, cfg.preview_text)
            img.save(out, optimize=True)
        except Exception as exc:
            # e.g. colour bitmap fonts. The family is still searchable by name and tagged from text only.
            errors.append(f"{fam['name']}: {type(exc).__name__}: {exc}")
            con.execute("UPDATE families SET specimen = NULL, needs_specimen = 0 WHERE id = ?", (fam["id"],))
            continue
        con.execute("UPDATE families SET specimen = ?, needs_specimen = 0 WHERE id = ?", (out.name, fam["id"]))
        done += 1
    con.commit()
    return done, errors
