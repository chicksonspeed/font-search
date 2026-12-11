"""SQLite storage. One file holds metadata, tags, descriptions, the keyword index and embeddings."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS families (
    id              INTEGER PRIMARY KEY,
    key             TEXT UNIQUE NOT NULL,      -- normalised family name
    name            TEXT NOT NULL,
    foundry         TEXT,
    designer        TEXT,
    style_count     INTEGER DEFAULT 0,
    is_variable     INTEGER DEFAULT 0,
    axes            TEXT,                      -- "wght 100-900, wdth 75-100"
    weight_min      INTEGER,
    weight_max      INTEGER,
    width_class     INTEGER,
    has_italic      INTEGER DEFAULT 0,
    is_mono         INTEGER DEFAULT 0,
    has_lowercase   INTEGER DEFAULT 1,
    is_symbol       INTEGER DEFAULT 0,
    glyph_count     INTEGER,
    scripts         TEXT,                      -- "latin latin-ext cyrillic greek"
    swedish         INTEGER DEFAULT 0,         -- has å ä ö Å Ä Ö
    specimen        TEXT,                      -- file name in specimens/
    needs_specimen  INTEGER DEFAULT 1,
    needs_tags      INTEGER DEFAULT 1,
    tagged_at       TEXT,
    tag_model       TEXT,
    description     TEXT,
    resembles       TEXT                       -- comma separated
);

CREATE TABLE IF NOT EXISTS styles (
    id              INTEGER PRIMARY KEY,
    family_id       INTEGER NOT NULL REFERENCES families(id) ON DELETE CASCADE,
    path            TEXT NOT NULL,
    face_index      INTEGER NOT NULL DEFAULT 0,  -- index inside .ttc collections
    ps_name         TEXT,
    full_name       TEXT,
    style_name      TEXT,
    weight          INTEGER,
    width_class     INTEGER,
    italic          INTEGER DEFAULT 0,
    is_variable     INTEGER DEFAULT 0,
    is_mono         INTEGER DEFAULT 0,
    has_lowercase   INTEGER DEFAULT 1,
    is_symbol       INTEGER DEFAULT 0,
    scripts         TEXT,
    swedish         INTEGER DEFAULT 0,
    glyph_count     INTEGER,
    axes            TEXT,                        -- JSON {"wght": [100, 900]}
    sha1            TEXT,
    size            INTEGER,
    mtime           REAL,
    UNIQUE(path, face_index)
);
CREATE INDEX IF NOT EXISTS styles_family ON styles(family_id);
CREATE INDEX IF NOT EXISTS styles_sha1 ON styles(sha1);

CREATE TABLE IF NOT EXISTS tags (
    family_id       INTEGER NOT NULL REFERENCES families(id) ON DELETE CASCADE,
    facet           TEXT NOT NULL,
    value           TEXT NOT NULL,
    rank            INTEGER DEFAULT 0,          -- 0 = strongest
    source          TEXT NOT NULL DEFAULT 'ai', -- 'ai' or 'manual'
    removed         INTEGER DEFAULT 0,          -- manual removal of an AI tag
    PRIMARY KEY (family_id, facet, value)
);

CREATE TABLE IF NOT EXISTS skipped (
    path            TEXT PRIMARY KEY,
    reason          TEXT,
    mtime           REAL
);

CREATE TABLE IF NOT EXISTS embeddings (
    family_id       INTEGER PRIMARY KEY REFERENCES families(id) ON DELETE CASCADE,
    model           TEXT,
    vector          BLOB
);

CREATE TABLE IF NOT EXISTS usage_log (
    at              TEXT DEFAULT CURRENT_TIMESTAMP,
    kind            TEXT,
    model           TEXT,
    input_tokens    INTEGER,
    output_tokens   INTEGER,
    note            TEXT
);

CREATE TABLE IF NOT EXISTS batches (
    id              TEXT PRIMARY KEY,
    created_at      TEXT DEFAULT CURRENT_TIMESTAMP,
    status          TEXT,
    family_ids      TEXT
);

CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(
    name, tags, description, extra,
    tokenize = 'unicode61 remove_diacritics 2'
);
"""


def connect(path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = WAL")
    con.executescript(SCHEMA)
    con.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    return con


def active_tags(con: sqlite3.Connection, family_id: int) -> dict[str, list[str]]:
    """Tags per facet with manual edits applied, strongest first."""
    rows = con.execute(
        "SELECT facet, value FROM tags WHERE family_id = ? AND removed = 0 "
        "ORDER BY facet, source = 'manual' DESC, rank",
        (family_id,),
    ).fetchall()
    out: dict[str, list[str]] = {}
    for r in rows:
        out.setdefault(r["facet"], []).append(r["value"])
    return out


def refresh_fts(con: sqlite3.Connection, family_id: int) -> None:
    fam = con.execute("SELECT * FROM families WHERE id = ?", (family_id,)).fetchone()
    con.execute("DELETE FROM fts WHERE rowid = ?", (family_id,))
    if fam is None:
        return
    tags = active_tags(con, family_id)
    extra = " ".join(tags.get("extra", []))
    tag_text = " ".join(v for f, vs in tags.items() if f != "extra" for v in vs)
    desc = " ".join(filter(None, [fam["description"], fam["resembles"]]))
    con.execute(
        "INSERT INTO fts(rowid, name, tags, description, extra) VALUES (?, ?, ?, ?, ?)",
        (family_id, fam["name"], tag_text, desc, extra),
    )
