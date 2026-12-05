"""After a demo reopen (spec 5.5) a NEW brief version goes to the Back Office once Discovery is
confirmed again. Version 1 = the first brief (table briefs). Version 2 = the brief after the reopen."""

from datetime import datetime, timezone

from shared.database import connect

BRIEFS = "CREATE TABLE IF NOT EXISTS briefs (case_id TEXT PRIMARY KEY, at TEXT NOT NULL)"
REOPENS = "CREATE TABLE IF NOT EXISTS demo_reopens (case_id TEXT PRIMARY KEY, at TEXT NOT NULL)"
VERSIONS = ("CREATE TABLE IF NOT EXISTS brief_versions (case_id TEXT NOT NULL,"
            " version INTEGER NOT NULL, at TEXT NOT NULL, PRIMARY KEY (case_id, version))")


def _ensure(db) -> None:
    for statement in (BRIEFS, REOPENS, VERSIONS):
        db.execute(statement)


def note_reopen(db_path, case_id: str, at: str | None = None) -> None:
    with connect(db_path) as db:
        _ensure(db)
        db.execute("INSERT OR IGNORE INTO demo_reopens VALUES (?, ?)",
                   (case_id, at or datetime.now(timezone.utc).isoformat()))


def pending(db_path) -> list[str]:
    """Cases reopened after the demo, confirmed again, first brief sent, version 2 not sent."""
    with connect(db_path) as db:
        _ensure(db)
        rows = db.execute(
            "SELECT case_id FROM demo_reopens WHERE case_id IN"
            " (SELECT case_id FROM discovery WHERE status = 'confirmed')"
            " AND case_id IN (SELECT case_id FROM briefs)"
            " AND case_id NOT IN (SELECT case_id FROM brief_versions WHERE version = 2)"
            " ORDER BY case_id").fetchall()
    return [r[0] for r in rows]


def note_sent(db_path, case_id: str, version: int, at: str) -> None:
    with connect(db_path) as db:
        _ensure(db)
        db.execute("INSERT OR IGNORE INTO brief_versions VALUES (?, ?, ?)", (case_id, version, at))