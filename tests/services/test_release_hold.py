"""Free tests: a client writing on an On hold case releases it, once."""

from services.front_desk.release_hold import release_if_on_hold
from shared import case_state
from shared.database import connect, create_database


def make(tmp_path, status):
    path = tmp_path / "main.db"
    create_database(path)
    with connect(path) as db:
        db.execute("INSERT INTO cases (case_id, contact_id, status, opened) VALUES ('C-1', 1, ?, 'x')",
                   (status,))
    return path


def test_release_puts_the_case_back_to_open_once(tmp_path):
    path = make(tmp_path, "on_hold")
    case_state.mark(path, "C-1", "On hold", "client silent for 15 days")
    assert release_if_on_hold(path, "C-1") is True
    assert case_state.current_mark(path, "C-1") is None
    with connect(path) as db:
        assert db.execute("SELECT status FROM cases").fetchone() == ("open",)
    assert release_if_on_hold(path, "C-1") is False


def test_other_cases_are_left_alone(tmp_path):
    path = make(tmp_path, "open")
    assert release_if_on_hold(path, "C-1") is False
    assert release_if_on_hold(path, "C-9") is False
    with connect(path) as db:
        assert db.execute("SELECT status FROM cases").fetchone() == ("open",)


def test_status_without_a_mark_is_still_released(tmp_path):
    path = make(tmp_path, "on_hold")
    assert release_if_on_hold(path, "C-1") is True