import os
import sqlite3
from datetime import datetime, timedelta, timezone

from shared.management import retention

NOW = datetime(2027, 3, 1, tzinfo=timezone.utc)
SCHEMA = """
CREATE TABLE cases (case_id TEXT PRIMARY KEY, contact_id INTEGER, status TEXT, opened TEXT, consent_at TEXT);
CREATE TABLE contacts (id INTEGER PRIMARY KEY, sender_key TEXT, address TEXT);
CREATE TABLE held_text (id INTEGER PRIMARY KEY, case_id TEXT, at TEXT, content TEXT);
CREATE TABLE drafts (approval_id INTEGER, content TEXT);
CREATE TABLE approvals (id INTEGER PRIMARY KEY, case_id TEXT);
CREATE TABLE emails (message_key TEXT, at TEXT, sender_key TEXT, text_key TEXT, case_id TEXT, status TEXT);
CREATE TABLE sent_mail (id INTEGER PRIMARY KEY, case_id TEXT, kind TEXT, at TEXT, anchor TEXT);
CREATE TABLE stops (scope TEXT PRIMARY KEY, reason TEXT);
CREATE TABLE case_marks (id INTEGER PRIMARY KEY, case_id TEXT, state TEXT, reason TEXT, at TEXT);
CREATE TABLE srs_flow (case_id TEXT, state TEXT);
CREATE TABLE case_facts (id INTEGER PRIMARY KEY, case_id TEXT, round INTEGER, at TEXT, item TEXT, status TEXT, value TEXT);
CREATE TABLE controls (key TEXT PRIMARY KEY, value TEXT);
"""


class FakeAudit:
    def __init__(self):
        self.rows = []
        self.pruned = []
        self.refuse = None

    def prune(self, before):
        if self.refuse:
            raise ValueError(self.refuse)
        self.pruned.append(before)
        return 0

    def append(self, actor, action, result, **kw):
        self.rows.append((actor, action, result, kw))

    def actions(self):
        return [r[1] for r in self.rows]


def day(n):
    return (NOW - timedelta(days=n)).isoformat()


def make(tmp_path):
    path = tmp_path / "main.db"
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    return path, db


def add_case(db, case_id, opened_days_ago):
    n = int(case_id[-1])
    db.execute("INSERT INTO contacts VALUES (?, ?, ?)", (n, f"key{n}", f"c{n}@example.com"))
    db.execute("INSERT INTO cases VALUES (?, ?, 'open', ?, ?)",
               (case_id, n, day(opened_days_ago), day(opened_days_ago)))
    db.execute("INSERT INTO case_facts (case_id, round, at, item, status, value) "
               "VALUES (?, 1, ?, 'name', 'known', 'Ali')", (case_id, day(opened_days_ago)))


def mark(db, case_id, state, days_ago):
    db.execute("INSERT INTO case_marks (case_id, state, reason, at) VALUES (?, ?, 'test', ?)",
               (case_id, state, day(days_ago)))


def status(path, case_id):
    db = sqlite3.connect(path)
    return db.execute("SELECT status FROM cases WHERE case_id = ?", (case_id,)).fetchone()[0]


def test_a_finished_case_is_erased_after_90_days_and_not_before(tmp_path):
    path, db = make(tmp_path)
    add_case(db, "C-1", 200); mark(db, "C-1", "Closed", 91)
    add_case(db, "C-2", 200); mark(db, "C-2", "Declined", 10)
    db.commit()
    audit = FakeAudit()
    retention.run(path, tmp_path / "mail", audit, NOW)
    check = sqlite3.connect(path)
    assert status(path, "C-1") == "erased"
    assert check.execute("SELECT address FROM contacts WHERE id = 1").fetchone()[0] == "[deleted]"
    assert check.execute("SELECT value FROM case_facts WHERE case_id = 'C-1'").fetchone()[0] == "[deleted]"
    assert status(path, "C-2") == "open"
    assert audit.actions() == ["retention.erase"] and audit.rows[0][3]["case_id"] == "C-1"


def test_a_cold_case_is_erased_but_active_and_running_ones_are_kept(tmp_path):
    path, db = make(tmp_path)
    add_case(db, "C-3", 120)
    add_case(db, "C-4", 120)
    db.execute("INSERT INTO emails VALUES ('m1', ?, 'k', 't', 'C-4', 'ready')", (day(5),))
    add_case(db, "C-5", 120)
    db.execute("INSERT INTO srs_flow VALUES ('C-5', 'handed_off')")
    db.commit()
    retention.run(path, tmp_path / "mail", FakeAudit(), NOW)
    assert status(path, "C-3") == "erased"
    assert status(path, "C-4") == "open"
    assert status(path, "C-5") == "open"


def test_a_dry_run_changes_nothing(tmp_path):
    path, db = make(tmp_path)
    add_case(db, "C-1", 200); mark(db, "C-1", "Cancelled", 100)
    db.commit()
    audit = FakeAudit()
    result = retention.run(path, tmp_path / "mail", audit, NOW, apply=False)
    assert [c for c, _ in result["cases"]] == ["C-1"]
    assert status(path, "C-1") == "open" and audit.rows == []


def test_raw_mail_older_than_30_days_is_deleted(tmp_path):
    path, db = make(tmp_path)
    db.commit()
    folder = tmp_path / "mail" / "processed"
    folder.mkdir(parents=True)
    for name, age in (("old.eml", 31), ("new.eml", 1)):
        (folder / name).write_text("fake mail")
        stamp = (NOW - timedelta(days=age)).timestamp()
        os.utime(folder / name, (stamp, stamp))
    audit = FakeAudit()
    retention.run(path, tmp_path / "mail", audit, NOW)
    assert not (folder / "old.eml").exists() and (folder / "new.eml").exists()
    assert audit.actions() == ["retention.mail"]


def test_the_cleanup_runs_at_most_once_a_week(tmp_path):
    path, db = make(tmp_path)
    db.commit()
    audit = FakeAudit()
    assert retention.run_if_due(path, tmp_path / "mail", audit, NOW) is not None
    assert retention.run_if_due(path, tmp_path / "mail", audit, NOW + timedelta(days=1)) is None
    assert retention.run_if_due(path, tmp_path / "mail", audit, NOW + timedelta(days=8)) is not None


def test_an_erased_case_is_not_erased_twice(tmp_path):
    path, db = make(tmp_path)
    add_case(db, "C-1", 200); mark(db, "C-1", "Closed", 120)
    db.commit()
    audit = FakeAudit()
    retention.run(path, tmp_path / "mail", audit, NOW)
    retention.run(path, tmp_path / "mail", audit, NOW + timedelta(days=7))
    assert audit.actions() == ["retention.erase"]