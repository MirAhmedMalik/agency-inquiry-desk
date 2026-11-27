"""The main SQLite database. Later steps add their tables to SCHEMA."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from shared.settings import ROOT

SCHEMA = """
CREATE TABLE IF NOT EXISTS llm_costs (
    id INTEGER PRIMARY KEY,
    at TEXT NOT NULL,           -- UTC
    case_id TEXT,
    agent TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    usd REAL NOT NULL           -- the estimate until the real cost is known
);
CREATE TABLE IF NOT EXISTS llm_cache (
    key TEXT PRIMARY KEY,
    reply TEXT NOT NULL,
    at TEXT NOT NULL
);
"""


def data_dir(app_env: str) -> Path:
    """Each environment (dev, test, demo) keeps its own data."""
    return ROOT / "var" / app_env


@contextmanager
def connect(path: Path):
    """One transaction: saved if the block succeeds, undone if it fails.

    The write lock is taken at the start, so two services cannot both act on
    the same old numbers (for example, both passing the cost cap).
    """
    db = sqlite3.connect(path, timeout=10, isolation_level=None)
    try:
        db.execute("BEGIN IMMEDIATE")
        yield db
        db.execute("COMMIT")
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise
    finally:
        db.close()


def create_database(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    try:
        db.executescript(SCHEMA)
    finally:
        db.close()
