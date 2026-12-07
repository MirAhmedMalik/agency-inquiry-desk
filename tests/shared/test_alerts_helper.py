"""Free tests: alert_if_needs_human turns only "needs human..." results into alerts."""

from shared.alerts import alert_if_needs_human
from shared.database import connect, create_database


def test_only_needs_human_text_becomes_an_alert(tmp_path):
    path = tmp_path / "main.db"
    create_database(path)
    assert alert_if_needs_human(path, "C-1", "already queued", "client question") is False
    assert alert_if_needs_human(path, "C-1", "needs human: writer: empty", "offer") is True
    assert alert_if_needs_human(path, "C-1", "needs human: writer: empty", "offer") is False
    with connect(path) as db:
        rows = db.execute("SELECT kind, detail FROM alerts").fetchall()
    assert rows == [("needs_human", "C-1: offer: needs human: writer: empty")]