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

    def append(self, actor, action, result, **kw):
        self.rows.append((actor, action, result, kw))

    def actions(self):
        return [r[1] for r in self.rows]


def day(n):
    return (NOW - timedelta(days=n)).isoformat()


def world(tmp_path, closed=True):
    db = sqlite3.connect(tmp_path / "main.db")
    age = 200 if closed else 5
    db.executescript(SCHEMA)
    db.execute("INSERT INTO contacts VALUES (1, 'k1', 'x'), (2, 'k2', 'y')")
    db.execute("INSERT INTO cases VALUES ('C-1', 1, 'active', ?, ?)", (day(age), day(age)))
    db.execute("INSERT INTO cases VALUES ('C-2', 2, 'active', ?, ?)", (day(5), day(5)))
    if closed:
        db.execute("INSERT INTO case_marks (case_id, state, reason, at) VALUES ('C-1', 'Closed', '', ?)",
                   (day(100),))
    db.commit()
    db.close()
    outbox = tmp_path / "mail" / "outbox"
    outbox.mkdir(parents=True)
    for name in ("C-1-code-2.eml", "C-1-srs_plain-v1.eml", "C-10-note.eml", "C-2-a.eml"):
        (outbox / name).write_text("fake", encoding="utf-8")
    for case in ("C-1", "C-2"):
        (tmp_path / "proposals" / case).mkdir(parents=True)
        (tmp_path / "proposals" / case / "offer-abc.pdf").write_bytes(b"%PDF fake")
    return outbox


def test_files_of_an_erased_case_go_and_others_stay(tmp_path):
    outbox = world(tmp_path)
    audit = FakeAudit()
    retention.run(tmp_path / "main.db", tmp_path / "mail", audit, NOW)
    assert sorted(p.name for p in outbox.iterdir()) == ["C-10-note.eml", "C-2-a.eml"]
    assert not (tmp_path / "proposals" / "C-1").exists()
    assert (tmp_path / "proposals" / "C-2" / "offer-abc.pdf").exists()
    assert "retention.files" in audit.actions()
    assert [r for r in audit.rows if r[1] == "retention.files"][0][3]["details"] == {"files": 3}


def test_dry_run_deletes_no_files(tmp_path):
    outbox = world(tmp_path)
    retention.run(tmp_path / "main.db", tmp_path / "mail", FakeAudit(), NOW, apply=False)
    assert len(list(outbox.iterdir())) == 4
    assert (tmp_path / "proposals" / "C-1" / "offer-abc.pdf").exists()


def test_nothing_due_means_no_files_touched(tmp_path):
    outbox = world(tmp_path, closed=False)
    audit = FakeAudit()
    retention.run(tmp_path / "main.db", tmp_path / "mail", audit, NOW)
    assert len(list(outbox.iterdir())) == 4
    assert "retention.files" not in audit.actions()


def test_unsafe_case_id_is_ignored(tmp_path):
    world(tmp_path)
    (tmp_path / "keep.txt").write_text("keep", encoding="utf-8")
    assert retention.erase_case_files(tmp_path / "mail", "../mail") == 0
    assert retention.erase_case_files(tmp_path / "mail", "C-*") == 0
    assert (tmp_path / "keep.txt").exists()
    assert len(list((tmp_path / "mail" / "outbox").iterdir())) == 4