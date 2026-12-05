"""Free tests: a client silent for 14+ days is put On hold (case_marks), once, and staff get an alert."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from services.front_desk.followup import FollowUp
from services.front_desk.sent_log import note_sent
from shared import case_state
from shared.clock import FakeClock
from shared.database import connect, create_database


class Audit:
    def __init__(self):
        self.rows = []

    def append(self, actor, action, result, case_id=None, details=None):
        self.rows.append((actor, action, result, case_id))


def world(tmp_path, silent_days):
    path = tmp_path / "main.db"
    create_database(path)
    clock = FakeClock(datetime(2026, 11, 30, 6, 0, tzinfo=timezone.utc))  # Monday, working hours
    with connect(path) as db:
        db.execute("INSERT INTO cases (case_id, contact_id, status, opened) VALUES ('C-1', 1, 'open', 'x')")
    note_sent(path, "C-1", "questions", (clock.now() - timedelta(days=silent_days)).isoformat(), 1)
    intake = SimpleNamespace(db_path=path, clock=clock, audit=Audit())
    return path, FollowUp(intake, tmp_path / "outbox"), intake


def test_fifteen_silent_days_puts_the_case_on_hold_once(tmp_path):
    path, followup, intake = world(tmp_path, 15)
    assert followup.run() == [("C-1", "on_hold")]
    assert case_state.current_mark(path, "C-1") == "On hold"
    with connect(path) as db:
        assert db.execute("SELECT status FROM cases WHERE case_id = 'C-1'").fetchone() == ("on_hold",)
        alerts = db.execute("SELECT kind, detail FROM alerts").fetchall()
    assert len(alerts) == 1 and alerts[0][0] == "on_hold" and "C-1" in alerts[0][1]
    assert followup.run() == []
    with connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM alerts").fetchone() == (1,)
    assert ("followup", "case.on_hold", "human told", "C-1") in intake.audit.rows


def test_two_silent_days_changes_nothing(tmp_path):
    path, followup, _ = world(tmp_path, 2)
    assert followup.run() == []
    assert case_state.current_mark(path, "C-1") is None
    with connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM alerts").fetchone() == (0,)
        assert db.execute("SELECT status FROM cases").fetchone() == ("open",)