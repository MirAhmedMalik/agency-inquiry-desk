"""Free test: a rejected handoff approval raises one alert, and only once."""

from types import SimpleNamespace

from services.back_office.handoff_run import request_handoffs
from shared.database import connect, create_database


def test_rejected_handoff_alerts_once(tmp_path):
    path = tmp_path / "main.db"
    create_database(path)
    with connect(path) as db:
        db.execute("CREATE TABLE IF NOT EXISTS srs_flow (case_id TEXT PRIMARY KEY, state TEXT,"
                   " version INTEGER)")
        db.execute("INSERT INTO approvals (action, case_id, item, version, content_hash,"
                   " contributors, status) VALUES ('approve_handoff', 'C-1', 'handoff', 1, 'h', '', 'rejected')")
    handoff = SimpleNamespace(flow=SimpleNamespace(db_path=path))
    request_handoffs(handoff)
    request_handoffs(handoff)
    with connect(path) as db:
        found = db.execute("SELECT kind, detail FROM alerts").fetchall()
        db.execute("UPDATE alerts SET seen_by = 'mir'")
    request_handoffs(handoff)  # seen alert is not raised again
    with connect(path) as db:
        total = db.execute("SELECT COUNT(*) FROM alerts").fetchone()[0]
    assert found == [("needs_human", "C-1: the Approver rejected the handoff")] and total == 1