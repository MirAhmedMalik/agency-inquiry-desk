"""The demo dashboard data builds in its own folder: C-1 ready, C-2 waiting."""

from scripts import demo_dashboard
from shared.database import connect


def test_demo_data_has_one_ready_case_and_one_waiting(tmp_path):
    flow = demo_dashboard.build(tmp_path / "demo")
    assert flow.can_hand_off("C-1")
    assert not flow.can_hand_off("C-2")
    assert (tmp_path / "demo" / "demo_logins.json").exists()
    with connect(tmp_path / "demo" / "main.db") as db:
        assert db.execute("SELECT COUNT(*) FROM cases").fetchone()[0] == 2