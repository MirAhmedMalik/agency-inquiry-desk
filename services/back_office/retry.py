"""Retries inbox messages left "new" after a failure. Only message types whose
handler is safe to run again are retried (a repeated brief is answered from the
saved reply). Stopped cases are skipped. Nothing is ever deleted.
"""

import json
from datetime import datetime, timezone

from shared.a2a.transport import IN_FLIGHT
from shared.database import connect

RETRY_TYPES = {"new_case_brief", "offer_accepted", "approval_result", "srs_client_approved",
                "client_answer", "change_request"}


async def retry_new(db_path, handler, control, audit, now=None, min_age: float = 60,
                    types=None) -> list[tuple[str, str]]:
    """Returns (case, what happened). Young messages are left to the receiver."""
    now = now or datetime.now(timezone.utc)
    types = RETRY_TYPES if types is None else types
    with connect(db_path) as db:
        rows = db.execute("SELECT id, at, case_id, type, sender, body FROM inbox"
                          " WHERE status = 'new' ORDER BY rowid").fetchall()
    done = []
    for message_id, at, case, kind, sender, body in rows:
        when = datetime.fromisoformat(at)
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        if kind not in types or message_id in IN_FLIGHT \
                or (now - when).total_seconds() < min_age \
                or control.stopped(case):
            continue
        content = {"id": message_id, "case_id": case, "type": kind, "sender": sender,
                   "body": json.loads(body)}
        try:
            await handler(content)
        except Exception as error:  # stays "new"; tried again next pass
            audit.append("back_office", "a2a.retry", "failed", case_id=case,
                         details={"error": type(error).__name__})
            done.append((case, "retry failed"))
            continue
        with connect(db_path) as db:
            db.execute("UPDATE inbox SET status = 'done' WHERE id = ?", (message_id,))
        audit.append("back_office", "a2a.retry", "done", case_id=case, details={"type": kind})
        done.append((case, "retried"))
    return done