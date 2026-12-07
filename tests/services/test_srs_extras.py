"""Free tests: the SRS detail extras show rounds, note, sign-offs, questions, answers and a
rejected handoff, and escape everything."""

from types import SimpleNamespace

from services.dashboard.srs_screens import extras
from shared.database import connect, create_database


def make(tmp_path):
    path = tmp_path / "main.db"
    create_database(path)
    with connect(path) as db:
        db.execute('CREATE TABLE IF NOT EXISTS srs_signoffs (case_id TEXT, version INTEGER,'
                   ' hash TEXT, kind TEXT, "by" TEXT, at TEXT)')
        db.execute("CREATE TABLE IF NOT EXISTS srs_questions (id INTEGER PRIMARY KEY, case_id TEXT,"
                   " version INTEGER, req TEXT, to_who TEXT, text TEXT, affects_client INTEGER,"
                   " status TEXT DEFAULT 'open')")
        db.execute("CREATE TABLE IF NOT EXISTS srs_answers (question_id INTEGER PRIMARY KEY,"
                   " answer TEXT NOT NULL)")
        db.execute("INSERT INTO srs_signoffs VALUES ('C-1', 1, 'h', 'qa', 'mir', '2026-12-05')")
        db.execute("INSERT INTO srs_questions (id, case_id, version, req, to_who, text,"
                   " affects_client, status) VALUES (1, 'C-1', 1, 'R1', 'client',"
                   " 'Do you need <b>Urdu</b>?', 1, 'closed')")
        db.execute("INSERT INTO srs_answers VALUES (1, 'No, English only')")
        db.execute("INSERT INTO approvals (action, case_id, item, version, content_hash,"
                   " contributors, status) VALUES ('approve_handoff', 'C-1', 'handoff', 1, 'h', '', 'rejected')")
    status = {"state": "drafting", "version": 1, "internal": 0, "client": 1, "qa": 2, "ops": 0,
              "note": "QA: the price line is missing"}
    return path, SimpleNamespace(db_path=path, status=lambda case: status)


def test_extras_show_everything_escaped(tmp_path):
    path, flow = make(tmp_path)
    page = extras(flow, "C-1")
    for text in ("client 1</span>", "qa 2</span>", "QA: the price line is missing", "mir", "No, English only",
                 "rejected by the Approver"):
        assert text in page
    assert "<b>Urdu</b>" not in page and "&lt;b&gt;Urdu&lt;/b&gt;" in page


def test_extras_work_with_no_extra_tables(tmp_path):
    path = tmp_path / "bare.db"
    import sqlite3
    sqlite3.connect(path).close()
    flow = SimpleNamespace(db_path=path, status=lambda case: {"state": "none", "version": 0})
    assert "Rounds used" in extras(flow, "C-9")