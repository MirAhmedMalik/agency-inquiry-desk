"""A note of every message that leaves, so silence can be measured."""

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS sent_mail (
    id INTEGER PRIMARY KEY, case_id TEXT NOT NULL, kind TEXT NOT NULL, at TEXT NOT NULL,
    anchor INTEGER, UNIQUE (case_id, kind, anchor));
"""


def note_sent(db_path: Path, case_id: str, kind: str, at: str, anchor: int | None = None) -> None:
    db = sqlite3.connect(db_path)
    try:
        db.executescript(SCHEMA)
        db.execute("INSERT OR IGNORE INTO sent_mail (case_id, kind, at, anchor) VALUES (?,?,?,?)",
                   (case_id, kind, at, anchor))
        db.commit()
    finally:
        db.close()
