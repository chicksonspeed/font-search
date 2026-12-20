"""Local web app and JSON API. Binds to 127.0.0.1 only."""

from __future__ import annotations

import io
import mimetypes
from functools import lru_cache
from pathlib import Path

import os
import signal
import threading

from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response

from . import config, db, refresh, search, tagger
from .vocab import FACETS

STATIC = Path(__file__).parent / "static"


def create_app(cfg: config.Config | None = None, refresh_on_start: bool = False) -> FastAPI:
    from contextlib import asynccontextmanager

    cfg = cfg or config.load()

    @asynccontextmanager
    async def lifespan(_app):
        if refresh_on_start:
            refresh.start(cfg)
        yield

    app = FastAPI(title="Font Search", docs_url="/api/docs", lifespan=lifespan)

    @app.middleware("http")
    async def same_origin_writes(request: Request, call_next):
        # Other websites can't send this header without a CORS preflight, which this server never allows.
        if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-font-search") != "1":
            return JSONResponse({"detail": "Missing X-Font-Search header"}, status_code=403)
        return await call_next(request)


    def con():
        c = db.connect(cfg.db_path)
        return c

    @lru_cache(maxsize=512)
    def face_bytes(path: str, face_index: int, mtime: float) -> tuple[bytes, str]:
        """Browsers can't load .ttc collections or every legacy file directly; extract one face as sfnt."""
        from fontTools.ttLib import TTFont
        f = TTFont(path, fontNumber=face_index)
        f.flavor = None
        buf = io.BytesIO()
        f.save(buf)
        kind = "font/otf" if "CFF " in f or "CFF2" in f else "font/ttf"
        return buf.getvalue(), kind

    @app.get("/", response_class=HTMLResponse)
    def index():
        return (STATIC / "index.html").read_text()

    @app.get("/icon.png")
    def icon():
        return FileResponse(STATIC / "icon.png", media_type="image/png", headers={"Cache-Control": "max-age=86400"})

    @app.get("/icon.svg")
    def icon_svg():
        return FileResponse(STATIC / "icon.svg", media_type="image/svg+xml", headers={"Cache-Control": "max-age=86400"})

    @app.get("/api/search")
    def api_search(q: str = "", italic: bool = False, variable: bool = False, mono: bool = False,
                   swedish: bool = False, script: str | None = None, min_weight: int | None = None,
                   max_weight: int | None = None, kind: str | None = None, favorites: bool = False,
                   recent: bool = False, limit: int = 60):
        f = search.Filters(italic=italic or None, variable=variable or None, mono=mono or None,
                           swedish=swedish or None, script=script or None,
                           min_weight=min_weight, max_weight=max_weight, kind=kind or None,
                           favorites=favorites, recent=recent)
        c = con()
        try:
            res = search.search(c, q, filters=f, limit=limit)
            return {"query": q, "parsed": search.parse(q), "results": [r.as_dict() for r in res]}
        finally:
            c.close()

    @app.post("/api/search/image")
    async def api_image(file: UploadFile = File(...), note: str = Form(""), limit: int = Form(60)):
        data = await file.read()
        mt = file.content_type or mimetypes.guess_type(file.filename or "")[0] or "image/png"
        if mt not in ("image/png", "image/jpeg", "image/gif", "image/webp"):
            raise HTTPException(400, "Use a PNG, JPEG, GIF or WebP image.")
        if len(data) > 5 * 1024 * 1024:
            data, mt = _shrink(data)
        c = con()
        try:
            try:
                d = tagger.describe_image(cfg, data, mt, note=note, con=c)
            except tagger.MissingKey as e:
                raise HTTPException(503, str(e))
            except Exception as e:  # API errors, unreadable output
                raise HTTPException(502, f"Image search failed: {e}")
            facets = {k: d.get(k, []) for k in ("classification", "subclass", "mood", "era", "genre",
                                                 "features", "extra")}
            res = search.search(c, " ".join(d.get("resembles", [])), facets=facets, limit=limit, semantic=False)
            return {"reading": d.get("reading", ""), "facets": facets, "resembles": d.get("resembles", []),
                    "results": [r.as_dict() for r in res]}
        finally:
            c.close()

    @app.get("/api/family/{fam_id}")
    def api_family(fam_id: int):
        c = con()
        try:
            d = search.family_detail(c, fam_id)
            if d is None:
                raise HTTPException(404)
            return d
        finally:
            c.close()

    @app.patch("/api/family/{fam_id}/tags")
    def api_edit(fam_id: int, body: dict = Body(...)):
        add = [(f, v) for f, v in body.get("add", [])]
        remove = [(f, v) for f, v in body.get("remove", [])]
        c = con()
        try:
            search.edit_tags(c, fam_id, add=add, remove=remove)
            return db.active_tags(c, fam_id)
        finally:
            c.close()

    @app.get("/api/font/{style_id}")
    def api_font(style_id: int):
        c = con()
        try:
            s = c.execute("SELECT path, face_index FROM styles WHERE id = ?", (style_id,)).fetchone()
        finally:
            c.close()
        if s is None or not Path(s["path"]).exists():
            raise HTTPException(404)
        p = Path(s["path"])
        headers = {"Cache-Control": "max-age=86400"}
        if p.suffix.lower() in (".woff", ".woff2", ".ttf", ".otf") and s["face_index"] == 0:
            mt = {".woff": "font/woff", ".woff2": "font/woff2", ".ttf": "font/ttf", ".otf": "font/otf"}[p.suffix.lower()]
            return FileResponse(p, media_type=mt, headers=headers)
        data, mt = face_bytes(str(p), s["face_index"], p.stat().st_mtime)
        return Response(data, media_type=mt, headers=headers)

    @app.get("/api/specimen/{fam_id}")
    def api_specimen(fam_id: int):
        c = con()
        try:
            r = c.execute("SELECT specimen FROM families WHERE id = ?", (fam_id,)).fetchone()
        finally:
            c.close()
        if not r or not r["specimen"]:
            raise HTTPException(404)
        return FileResponse(cfg.specimen_dir / r["specimen"], media_type="image/png")

    @app.post("/api/reveal/{style_id}")
    def api_reveal(style_id: int):
        import subprocess, sys
        c = con()
        try:
            s = c.execute("SELECT path FROM styles WHERE id = ?", (style_id,)).fetchone()
        finally:
            c.close()
        if s is None:
            raise HTTPException(404)
        if sys.platform == "darwin":
            subprocess.run(["open", "-R", s["path"]], check=False)
        return {"path": s["path"]}

    @app.get("/api/meta")
    def api_meta():
        c = con()
        try:
            q = lambda sql: c.execute(sql).fetchone()[0]
            try:
                tagger.api_key()
                has_key = True
            except tagger.MissingKey:
                has_key = False
            return {
                "facets": FACETS,
                "preview_text": cfg.preview_text,
                "families": q("SELECT COUNT(*) FROM families"),
                "tagged": q("SELECT COUNT(*) FROM families WHERE tagged_at IS NOT NULL"),
                "image_search": has_key,
                "refresh": refresh.snapshot(),
            }
        finally:
            c.close()

    @app.get("/api/library")
    def api_library():
        c = con()
        try:
            out = search.library(c)
            try:
                tagger.api_key()
                out["image_search"] = True
            except tagger.MissingKey:
                out["image_search"] = False
            out["refresh"] = refresh.snapshot()
            out["preview_text"] = cfg.preview_text
            out["api"] = 2
            return out
        finally:
            c.close()

    @app.post("/api/family/{fam_id}/favorite")
    def api_favorite(fam_id: int, body: dict = Body(...)):
        c = con()
        try:
            pair = [("list", "favorite")]
            if body.get("on"):
                search.edit_tags(c, fam_id, add=pair)
            else:
                search.edit_tags(c, fam_id, remove=pair)
            return {"favorite": bool(body.get("on"))}
        finally:
            c.close()

    @app.post("/api/key")
    def api_key(body: dict = Body(...)):
        try:
            tagger.set_key(str(body.get("key", "")))
        except tagger.MissingKey as e:
            raise HTTPException(400, str(e))
        except Exception as e:
            name = type(e).__name__
            if "Authentication" in name or "Permission" in name:
                raise HTTPException(400, "This API key doesn't work. Check that you copied all of it.")
            raise HTTPException(502, f"Could not check the key: {e}")
        if refresh.snapshot()["state"] == "idle":
            refresh.start(cfg)  # describe any fonts that waited for a key
        return {"ok": True}

    @app.get("/api/folders")
    def api_folders():
        system = str(Path("~/Library/Fonts").expanduser())
        out = []
        for raw in config.raw_font_dirs(cfg):
            p = Path(raw).expanduser()
            out.append({"path": raw, "resolved": str(p), "exists": p.is_dir(), "system": str(p) == system})
        return {"folders": out}

    @app.post("/api/folders")
    def api_folders_edit(body: dict = Body(...)):
        dirs = config.raw_font_dirs(cfg)
        for p in body.get("add", []):
            p = str(Path(p).expanduser().resolve())
            if not Path(p).is_dir():
                raise HTTPException(400, f"Not a folder: {p}")
            dirs.append(p)
        remove = {str(Path(p).expanduser()) for p in body.get("remove", [])}
        dirs = [d for d in dirs if str(Path(d).expanduser()) not in remove]
        config.save_font_dirs(cfg, dirs)
        if body.get("refresh", True) and refresh.snapshot()["state"] == "idle":
            refresh.start(cfg)
        return api_folders()

    @app.post("/api/refresh")
    def api_refresh():
        if refresh.snapshot()["state"] == "idle":
            refresh.start(cfg)
        return refresh.snapshot()

    @app.post("/api/quit")
    def api_quit():
        threading.Timer(0.4, lambda: os.kill(os.getpid(), signal.SIGINT)).start()
        return {"ok": True}

    return app


def _shrink(data: bytes) -> tuple[bytes, str]:
    from PIL import Image
    im = Image.open(io.BytesIO(data))
    im.thumbnail((1568, 1568))
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "JPEG", quality=88)
    return buf.getvalue(), "image/jpeg"
