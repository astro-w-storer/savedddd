import os
import sqlite3
from pathlib import Path

import sqlite_vec

ROOT = Path(os.environ.get("REELLIB_HOME") or Path(__file__).resolve().parents[2])
DATA = ROOT / "data"
DB_PATH = DATA / "library.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS reels (
    shortcode   TEXT PRIMARY KEY,
    kind        TEXT NOT NULL,
    url         TEXT NOT NULL,
    owner       TEXT,
    caption     TEXT,
    sent_at     INTEGER NOT NULL,
    status      TEXT NOT NULL DEFAULT 'new',
    error       TEXT,
    video_path  TEXT,
    thumb_path  TEXT,
    duration    REAL,
    transcript  TEXT,
    ocr_text    TEXT,
    summary     TEXT,
    topics      TEXT,
    keywords    TEXT,
    entities    TEXT,
    tagged_at   INTEGER
);
CREATE TABLE IF NOT EXISTS deleted (shortcode TEXT PRIMARY KEY, deleted_at INTEGER NOT NULL, record TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS collections (key TEXT PRIMARY KEY, title TEXT NOT NULL, codes TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tag_rules (tag TEXT PRIMARY KEY, name TEXT NOT NULL, use TEXT, keywords INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS reels_sent ON reels(sent_at);
CREATE INDEX IF NOT EXISTS reels_status ON reels(status);

CREATE VIRTUAL TABLE IF NOT EXISTS reels_fts USING fts5(
    caption, owner, transcript, ocr_text, summary, keywords, topics,
    content='reels', content_rowid='rowid', tokenize='unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS reels_ai AFTER INSERT ON reels BEGIN
    INSERT INTO reels_fts(rowid, caption, owner, transcript, ocr_text, summary, keywords, topics)
    VALUES (new.rowid, new.caption, new.owner, new.transcript, new.ocr_text, new.summary, new.keywords, new.topics);
END;
CREATE TRIGGER IF NOT EXISTS reels_ad AFTER DELETE ON reels BEGIN
    INSERT INTO reels_fts(reels_fts, rowid, caption, owner, transcript, ocr_text, summary, keywords, topics)
    VALUES ('delete', old.rowid, old.caption, old.owner, old.transcript, old.ocr_text, old.summary, old.keywords, old.topics);
END;
CREATE TRIGGER IF NOT EXISTS reels_au AFTER UPDATE ON reels BEGIN
    INSERT INTO reels_fts(reels_fts, rowid, caption, owner, transcript, ocr_text, summary, keywords, topics)
    VALUES ('delete', old.rowid, old.caption, old.owner, old.transcript, old.ocr_text, old.summary, old.keywords, old.topics);
    INSERT INTO reels_fts(rowid, caption, owner, transcript, ocr_text, summary, keywords, topics)
    VALUES (new.rowid, new.caption, new.owner, new.transcript, new.ocr_text, new.summary, new.keywords, new.topics);
END;
"""


EMBED_DIM = 1024

EXTRA_COLUMNS = {
    "media": "TEXT",
    "attempts": "INTEGER NOT NULL DEFAULT 0",
    "next_attempt_at": "INTEGER",
    "extracted_at": "INTEGER",
    "embedded_at": "INTEGER",
    "posted_at": "INTEGER",
}


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=60)
    con.row_factory = sqlite3.Row
    con.enable_load_extension(True)
    sqlite_vec.load(con)
    con.enable_load_extension(False)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    con.execute(f"CREATE VIRTUAL TABLE IF NOT EXISTS reels_vec USING vec0(embedding float[{EMBED_DIM}] distance_metric=cosine)")
    cols = {r[1] for r in con.execute("PRAGMA table_info(reels)")}
    for name, decl in EXTRA_COLUMNS.items():
        if name not in cols:
            con.execute(f"ALTER TABLE reels ADD COLUMN {name} {decl}")
    return con
