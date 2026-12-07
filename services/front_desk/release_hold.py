"""A client who was silent writes again: the case leaves On hold (spec 5.5) and reminders restart.

Only a case that FollowUp put on hold (cases.status 'on_hold') is released here."""

from shared import case_state
from shared.database import connect


def release_if_on_hold(db_path, case_id: str) -> bool:
    with connect(db_path) as db:
        row = db.execute("SELECT status FROM cases WHERE case_id = ?", (case_id,)).fetchone()
        if row is None or row[0] != "on_hold":
            return False
        db.execute("UPDATE cases SET status = 'open' WHERE case_id = ?", (case_id,))
    if case_state.current_mark(db_path, case_id) == "On hold":
        case_state.release(db_path, case_id, "the client wrote back")
    return True