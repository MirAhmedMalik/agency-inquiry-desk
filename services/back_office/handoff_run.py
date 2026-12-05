"""Handoff wiring. A case in state "ready" (every sign-off on the newest version) gets ONE
handoff approval request per SRS version. When the approved token arrives (approval_result,
item "handoff"), the Handoff drives the tool server. Nothing is rolled back; a failure
means a human looks. The welcome message is a draft: a human approves it before it is sent.
"""

from shared.alerts import raise_alert
from shared.auth import Denied
from shared.database import connect

SCHEMA = ("CREATE TABLE IF NOT EXISTS handoff_requests (case_id TEXT NOT NULL,"
          " version INTEGER NOT NULL, PRIMARY KEY (case_id, version))")


def request_handoffs(handoff, stopped=lambda case: False) -> list[tuple[str, str]]:
    flow = handoff.flow
    with connect(flow.db_path) as db:
        db.execute(SCHEMA)
        rows = db.execute("SELECT case_id, version FROM srs_flow WHERE state = 'ready'"
                          " ORDER BY case_id").fetchall()
        asked = {tuple(r) for r in db.execute("SELECT case_id, version FROM handoff_requests")}
    done = []
    for case, version in rows:
        if (case, version) in asked or stopped(case):
            continue
        try:
            if not flow.can_hand_off(case):
                continue
            number, _ = handoff.request_approval(handoff.build_plan(case))
        except Denied as problem:
            done.append((case, f"skipped: {problem}"))
            continue
        except Exception as error:  # not marked: tried again next pass
            done.append((case, f"failed: {type(error).__name__}"))
            continue
        with connect(flow.db_path) as db:
            db.execute("INSERT OR IGNORE INTO handoff_requests VALUES (?, ?)", (case, version))
        done.append((case, f"handoff approval requested as {number}"))
    fresh = []
    with connect(flow.db_path) as db:
        db.execute("CREATE TABLE IF NOT EXISTS handoff_rejected (approval_id INTEGER PRIMARY KEY)")
        if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'approvals'").fetchone():
            for approval_id, case in db.execute(
                    "SELECT id, case_id FROM approvals WHERE action = 'approve_handoff'"
                    " AND status = 'rejected'").fetchall():
                if db.execute("INSERT OR IGNORE INTO handoff_rejected VALUES (?)",
                              (approval_id,)).rowcount == 1:
                    fresh.append(case)
    for case in fresh:  # one alert per rejection, never repeated
        raise_alert(flow.db_path, "needs_human", f"{case}: the Approver rejected the handoff")
    return done


async def _drive(handoff, make_client, key, plan, token):
    try:
        async with make_client() as client:
            return await handoff.run(client, "handoff", key, plan, token)
    except BaseExceptionGroup as group:  # the tool session wraps the real error
        error = group
        while isinstance(error, BaseExceptionGroup):
            error = error.exceptions[0]
        raise error from None


async def run_handoff(handoff, make_client, agents, case: str, body: dict) -> str:
    if body["decision"] != "approved":
        return "ignored: not approved"
    if handoff.flow.status(case)["state"] != "ready":
        return "skipped: the case is not ready (already handed off?)"
    try:
        plan = handoff.build_plan(case)
        result = await _drive(handoff, make_client, agents.issue("handoff", case), plan,
                              body["approval_token"])
    except Denied as problem:
        raise_alert(handoff.flow.db_path, "needs_human",
                    f"{case}: handoff refused: {str(problem)[:100]}")
        return f"needs human: refused: {str(problem)[:100]}"
    if not result["finished"]:
        failed = ", ".join(sorted(result["failed"]))[:100]
        raise_alert(handoff.flow.db_path, "needs_human", f"{case}: handoff failed: {failed}")
        return "needs human: failed: " + failed
    handoff.welcome_draft(case)
    return "finished"