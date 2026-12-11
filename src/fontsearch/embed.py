"""Optional local semantic search.

If `fastembed` is installed (pip extra "semantic"), every family's tags and description are
embedded once, locally, and queries are compared by cosine similarity. Without it, search
still works through the vocabulary, synonyms and the keyword index.
"""

from __future__ import annotations

import sqlite3

import numpy as np

from . import db

MODEL = "BAAI/bge-small-en-v1.5"
_model = None


def available() -> bool:
    try:
        import fastembed  # noqa: F401
        return True
    except ImportError:
        return False


def _get():
    global _model
    if _model is None:
        from fastembed import TextEmbedding
        _model = TextEmbedding(MODEL)
    return _model


def _doc(con: sqlite3.Connection, fam: sqlite3.Row) -> str:
    tags = db.active_tags(con, fam["id"])
    words = " ".join(v.replace("-", " ") for vs in tags.values() for v in vs)
    return f"{fam['name']}. {fam['description'] or ''} {words}"


def update(con: sqlite3.Connection, progress=None) -> int:
    if not available():
        return 0
    fams = con.execute(
        "SELECT * FROM families WHERE tagged_at IS NOT NULL AND id NOT IN (SELECT family_id FROM embeddings)"
    ).fetchall()
    if not fams:
        return 0
    docs = [_doc(con, f) for f in fams]
    vecs = list(_get().embed(docs))
    for f, v in zip(fams, vecs):
        v = np.asarray(v, dtype=np.float32)
        v /= np.linalg.norm(v) or 1.0
        con.execute("INSERT OR REPLACE INTO embeddings(family_id, model, vector) VALUES (?, ?, ?)",
                    (f["id"], MODEL, v.tobytes()))
    con.commit()
    return len(fams)


def similarities(con: sqlite3.Connection, query: str) -> dict[int, float]:
    if not available():
        return {}
    rows = con.execute("SELECT family_id, vector FROM embeddings WHERE model = ?", (MODEL,)).fetchall()
    if not rows:
        return {}
    q = np.asarray(next(iter(_get().query_embed([query]))), dtype=np.float32)
    q /= np.linalg.norm(q) or 1.0
    mat = np.stack([np.frombuffer(r["vector"], dtype=np.float32) for r in rows])
    sims = mat @ q
    return {r["family_id"]: float(s) for r, s in zip(rows, sims)}
