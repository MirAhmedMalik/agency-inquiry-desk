"""Free tests: intake outcomes that need a person become dashboard alerts; normal ones do not."""

from types import SimpleNamespace

from services.front_desk.loop import FrontDesk
from shared.database import connect, create_database


def alerts(path):
    with connect(path) as db:
        return db.execute("SELECT kind, detail FROM alerts ORDER BY id").fetchall()


def test_only_outcomes_that_need_a_person_raise_alerts(tmp_path):
    path = tmp_path / "main.db"
    create_database(path)
    desk = SimpleNamespace(intake=SimpleNamespace(db_path=path))
    for status, case, reason in [("quarantined", "C-1", "suspicious"), ("needs_human", "C-2", "not in English"),
                                 ("stopped", "C-3", "asked to stop"), ("paused", "C-4", "bounce"),
                                 ("ready", "C-5", ""), ("needs_consent", "C-6", ""), ("ignored", "C-7", "x")]:
        FrontDesk.alert_outcome(desk, SimpleNamespace(status=status, case_id=case, reason=reason))
    found = alerts(path)
    assert [k for k, _ in found] == ["attacks", "needs_human", "needs_human", "needs_human"]
    assert "C-2" in found[1][1] and "not in English" in found[1][1]