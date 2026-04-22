from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path

_DB_PATH = Path(__file__).parent.parent / "data" / "job_bot.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    url                  TEXT NOT NULL UNIQUE,
    url_fingerprint      TEXT NOT NULL UNIQUE,
    content_fingerprint  TEXT,
    platform             TEXT NOT NULL,
    company              TEXT NOT NULL,
    title                TEXT NOT NULL,
    location             TEXT,
    remote               INTEGER DEFAULT 0,
    description          TEXT,
    posted_at            TEXT,
    discovered_at        TEXT NOT NULL DEFAULT (datetime('now')),
    status               TEXT NOT NULL DEFAULT 'discovered'
        CHECK(status IN ('discovered','filtered_out','queued','applying','applied','failed','skipped'))
);

CREATE TABLE IF NOT EXISTS filter_decisions (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id     INTEGER NOT NULL REFERENCES jobs(id),
    score      REAL NOT NULL,
    reason     TEXT,
    decided_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS applications (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id          INTEGER NOT NULL REFERENCES jobs(id),
    cover_letter    TEXT,
    submitted_at    TEXT,
    success         INTEGER,
    error_detail    TEXT,
    confirmation_id TEXT,
    attempt_count   INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS digest_log (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    sent_at       TEXT NOT NULL DEFAULT (datetime('now')),
    date_covered  TEXT NOT NULL UNIQUE,
    jobs_applied  INTEGER,
    jobs_filtered INTEGER,
    errors        INTEGER
);
"""


def init_schema(db_path: Path = _DB_PATH) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(_SCHEMA)


@contextmanager
def get_connection(db_path: Path = _DB_PATH):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
