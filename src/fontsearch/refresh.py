"""Background refresh while the app runs: pick up new or removed fonts and describe new ones.

The web page polls /api/meta and shows the status line, so nobody has to run `scan` and `tag` by hand.
"""

from __future__ import annotations

import threading
import traceback

from .config import Config
from . import config, db, embed, scan, specimen, tagger

STATUS: dict = {"state": "idle", "message": "", "done": 0, "total": 0, "generation": 0}
_lock = threading.Lock()


def _set(**kw) -> None:
    with _lock:
        STATUS.update(kw)


def snapshot() -> dict:
    with _lock:
        return dict(STATUS)


def run(cfg: Config) -> None:
    cfg = config.load(cfg.home)  # pick up font folders added since the app started
    con = db.connect(cfg.db_path)
    try:
        _set(state="scanning", message="Looking for new fonts…", done=0, total=0)
        rep = scan.scan(cfg, con)
        specimen.render_pending(cfg, con)
        changed = bool(rep.files_new_or_changed or rep.files_removed)
        final = ""
        fams = tagger.pending(con)
        if fams:
            try:
                tagger.api_key()
            except tagger.MissingKey:
                _set(state="idle", message=f"{len(fams)} new fonts are not described yet: the API key is missing.",
                     generation=STATUS["generation"] + 1)
                return
            _set(state="tagging", message=f"Describing {len(fams)} new fonts…", done=0, total=len(fams))
            done, errors = tagger.tag_now(
                cfg, con, fams,
                progress=lambda n, total, name: _set(done=n, message=f"Describing new fonts: {n} of {total}"),
            )
            changed = True
            if errors:
                final = f"{len(errors)} fonts could not be described. They are still searchable by name."
        embed.update(con)
        _set(state="idle", message=final, generation=STATUS["generation"] + (1 if changed else 0))
    except Exception as exc:  # never take the server down
        traceback.print_exc()
        _set(state="idle", message=f"Update failed: {exc}")
    finally:
        con.close()


def start(cfg: Config) -> threading.Thread:
    t = threading.Thread(target=run, args=(cfg,), daemon=True, name="fontsearch-refresh")
    t.start()
    return t
