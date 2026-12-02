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
CREATE TABLE IF NOT EXISTS staff (
    username TEXT PRIMARY KEY,
    password TEXT NOT NULL,     -- scrypt hash
    totp TEXT NOT NULL,         -- encrypted
    roles TEXT NOT NULL,
    failed INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,
    last_step INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,     -- fingerprint only
    username TEXT NOT NULL,
    created TEXT NOT NULL,
    seen TEXT NOT NULL,
    password_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS agent_keys (
    agent TEXT NOT NULL,
    case_id TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    PRIMARY KEY (agent, case_id)
);
CREATE TABLE IF NOT EXISTS approvals (
    id INTEGER PRIMARY KEY,
    action TEXT NOT NULL,
    case_id TEXT,
    item TEXT NOT NULL,
    version INTEGER NOT NULL,
    content_hash TEXT NOT NULL,
    contributors TEXT NOT NULL,
    status TEXT NOT NULL,       -- waiting, approved, rejected, used, void
    approver TEXT,
    token TEXT,                 -- fingerprint only
    expires TEXT
);
CREATE TABLE IF NOT EXISTS stops (
    scope TEXT PRIMARY KEY,     -- 'system' or a case number
    reason TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS contacts (   -- the ONLY place a client address is kept
    id INTEGER PRIMARY KEY,
    sender_key TEXT NOT NULL UNIQUE,    -- keyed fingerprint
    address TEXT NOT NULL               -- encrypted
);
CREATE TABLE IF NOT EXISTS cases (
    case_id TEXT PRIMARY KEY,
    contact_id INTEGER NOT NULL,
    status TEXT NOT NULL,   -- waiting_consent, open, needs_human, quarantined, stopped
    opened TEXT NOT NULL,
    consent_at TEXT
);
CREATE TABLE IF NOT EXISTS threads (thread_key TEXT PRIMARY KEY, case_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS emails (     -- which emails were handled
    message_key TEXT PRIMARY KEY,
    at TEXT NOT NULL,
    sender_key TEXT NOT NULL,
    text_key TEXT NOT NULL,
    case_id TEXT,
    status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS held_text (  -- cleaned email text, encrypted
    id INTEGER PRIMARY KEY,
    case_id TEXT NOT NULL,
    at TEXT NOT NULL,
    content TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS blocked_senders (sender_key TEXT PRIMARY KEY, reason TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS discovery (
    case_id TEXT PRIMARY KEY,
    rounds INTEGER NOT NULL,
    extra INTEGER NOT NULL,
    status TEXT NOT NULL,   -- asking, summary, confirmed, needs_human
    last_held INTEGER NOT NULL,
    data TEXT NOT NULL      -- encrypted
);
CREATE TABLE IF NOT EXISTS case_facts (  -- only ever added to
    id INTEGER PRIMARY KEY,
    case_id TEXT NOT NULL,
    round INTEGER NOT NULL,
    at TEXT NOT NULL,
    item TEXT NOT NULL,
    status TEXT NOT NULL,   -- known, assumed, conflict
    value TEXT NOT NULL     -- encrypted
);
CREATE TABLE IF NOT EXISTS overrides (   -- emergency overrides of four-eyes (spec 11)
    approval_id INTEGER PRIMARY KEY,
    by TEXT NOT NULL,
    reason TEXT NOT NULL,
    at TEXT NOT NULL,
    reviewed_by TEXT,
    verdict TEXT,
    note TEXT
);
CREATE TABLE IF NOT EXISTS drafts (approval_id INTEGER PRIMARY KEY, content TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS approval_info (
    approval_id INTEGER PRIMARY KEY,
    created TEXT NOT NULL,
    reasons TEXT NOT NULL,
    viewed TEXT,
    seconds REAL,           -- from first view to decision
    spot_check INTEGER NOT NULL DEFAULT 0,
    reminded TEXT,
    escalated TEXT
);
CREATE TABLE IF NOT EXISTS client_codes (
    id INTEGER PRIMARY KEY,
    case_id TEXT NOT NULL,
    item TEXT NOT NULL,
    version INTEGER NOT NULL,
    content_hash TEXT NOT NULL,
    fingerprint TEXT NOT NULL,  -- never the code itself
    expires TEXT NOT NULL,
    wrong INTEGER NOT NULL,
    status TEXT NOT NULL,       -- open, confirmed, replaced, locked
    confirmed_at TEXT
);
CREATE TABLE IF NOT EXISTS controls (key TEXT PRIMARY KEY, value TEXT NOT NULL);  -- 'mode'
CREATE TABLE IF NOT EXISTS pauses (
    scope TEXT PRIMARY KEY,     -- 'agent:<name>' or 'team:<name>'
    reason TEXT NOT NULL,
    by TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback (   -- "this answer was wrong"; feeds the test set
    id INTEGER PRIMARY KEY,
    at TEXT NOT NULL,
    case_id TEXT,
    agent TEXT NOT NULL,
    note TEXT NOT NULL,
    by TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY,
    at TEXT NOT NULL,
    kind TEXT NOT NULL,         -- cost, errors, attacks, stuck, silent
    detail TEXT NOT NULL,
    seen_by TEXT                -- set when a human acknowledges it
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
