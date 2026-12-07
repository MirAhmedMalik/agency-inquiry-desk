"""The demo changes what the client wants (spec 5.5): Discovery reopens ONCE, for one extra round.

Counts only when the offer was really sent (approval status "used", as for the summary), the client
has not approved it, Discovery is confirmed, no extra round was used, and no SRS has started."""

from services.front_desk import rebrief
from shared.database import connect


def reopen_if_demo(db_path, cases, client, case_id: str) -> bool:
    state = cases.state(case_id)
    if state.get("status") != "confirmed" or state.get("extra", 1) != 0:
        return False
    if client.is_approved(case_id, "offer"):
        return False
    with connect(db_path) as db:
        offer = db.execute("SELECT status FROM approvals WHERE case_id = ? AND item = 'offer'"
                           " ORDER BY version DESC LIMIT 1", (case_id,)).fetchone()
        has_table = db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND"
                               " name = 'accepted'").fetchone()
        started = has_table and db.execute("SELECT 1 FROM accepted WHERE case_id = ?",
                                           (case_id,)).fetchone()
    if offer != ("used",) or started:
        return False
    cases.reopen_after_demo(case_id)
    rebrief.note_reopen(db_path, case_id)
    return True