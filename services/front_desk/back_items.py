"""Approved Back Office items (SRS, handoff): the parked one-use token goes to the
Back Office as an approval_result message, then is forgotten here.
"""

from shared.a2a import messages

BACK_ACTIONS = {"approve_srs", "approve_handoff"}


async def send_back_items(queue, send) -> list[tuple[str, str]]:
    """send(case_id, body) -> "accepted" / "duplicate" / "rejected"."""
    done = []
    for number, target, token in queue.ready():
        if target.action not in BACK_ACTIONS or target.case_id is None:
            continue
        body = {"item": target.item, "item_version": target.version, "decision": "approved",
                "approval_token": token}
        try:
            messages.check_body("approval_result", body)
        except messages.Rejected as problem:  # the token could never be accepted
            queue.audit.append("sender", "ready_action", "refused", case_id=target.case_id,
                               details={"request": number, "reason": str(problem)[:120]})
            queue.clear(number)
            done.append((str(number), f"refused: {problem}"))
            continue
        try:
            result = await send(target.case_id, body)
        except Exception as error:  # Back Office down: the token stays parked, try next pass
            done.append((str(number), f"will retry: {type(error).__name__}"))
            continue
        if result in ("accepted", "duplicate"):
            queue.clear(number)
        queue.audit.append("front_desk", "a2a.approval_result", result, case_id=target.case_id)
        done.append((str(number), f"approval {result}"))
    return done