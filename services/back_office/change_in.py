"""change_request -> an open change (AfterDeal.open_change). The same text is never opened twice.
Pricing the change (matching, estimate, change_quote) is the next piece.
"""

from shared.database import connect


def accept_change(deal, case: str, body: dict) -> str:
    text = body["description"][:1500]
    with connect(deal.db_path) as db:
        if db.execute("SELECT 1 FROM change_requests WHERE case_id = ? AND text = ?",
                      (case, text)).fetchone():
            return "skipped: this change is already open"
    return f"change {deal.open_change(case, text)} opened"