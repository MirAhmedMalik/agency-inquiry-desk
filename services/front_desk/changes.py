"""A change order that a human decided on goes to the Back Office once (change_request).
The Back Office opens the change; pricing it comes in the next piece.
"""

from services.front_desk.agents.scope_watcher import SCHEMA as SCOPE_SCHEMA
from shared.a2a import messages
from shared.alerts import raise_alert
from shared.database import connect

SCHEMA = ("CREATE TABLE IF NOT EXISTS change_sent (decision INTEGER PRIMARY KEY,"
          " status TEXT NOT NULL)")


def _mark(db_path, number: int, status: str) -> None:
    with connect(db_path) as db:
        db.execute("INSERT OR REPLACE INTO change_sent VALUES (?, ?)", (number, status))


async def send_changes(db_path, audit, send) -> list[tuple[str, str]]:
    """send(case_id, body) -> "accepted" / "duplicate" / "rejected"."""
    with connect(db_path) as db:
        db.execute(SCOPE_SCHEMA.strip())
        db.execute(SCHEMA)
        rows = db.execute("SELECT id, case_id, request FROM scope_decisions WHERE status ="
                          " 'decided' AND choice = 'change_order' AND id NOT IN"
                          " (SELECT decision FROM change_sent) ORDER BY id").fetchall()
    done = []
    for number, case, request in rows:
        body = {"description": request}
        try:
            messages.check_body("change_request", body)
        except messages.Rejected as problem:  # a human must look; never sent
            _mark(db_path, number, "needs_human")
            raise_alert(db_path, "needs_human",
                        f"{case}: change request {number} was refused and not sent")
            audit.append("front_desk", "a2a.change_request", "needs human", case_id=case,
                         details={"reason": str(problem)[:100]})
            done.append((case, "change needs a human"))
            continue
        try:
            result = await send(case, body)
        except Exception as error:  # Back Office down: tried again next pass
            done.append((case, f"will retry: {type(error).__name__}"))
            continue
        if result in ("accepted", "duplicate"):
            _mark(db_path, number, "sent")
        done.append((case, f"change_request {result}"))
    return done