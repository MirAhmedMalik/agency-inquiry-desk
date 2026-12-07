"""Acts on approved items. Each parked token is used once, then forgotten.

Plain text drafts are sent here. Offers (they also need the Owner's price
approval and the PDF) and Back Office items (sent over A2A) are handled in
later wiring pieces and stay parked until then.
"""

from pathlib import Path

from services.front_desk import outbound
from services.front_desk.intake.pipeline import Intake
from shared.approval_queue import ApprovalQueue
from shared.auth import Denied

LATER = {"offer", "price", "srs_plain"}


def act_on_ready(queue: ApprovalQueue, intake: Intake, outbox: Path) -> list[tuple[int, str]]:
    """Returns (request, result) for every item handled: "sent" or "refused: why"."""
    done = []
    for number, target, token in queue.ready():
        if target.action != "approve_outgoing" or target.item in LATER \
                or target.item.startswith("change-"):
            continue
        try:
            outbound.send(queue.approvals, intake, token, target, queue.content(number), outbox)
            result = "sent"
        except (Denied, ValueError) as problem:
            result = f"refused: {problem}"
            queue.audit.append("sender", "ready_action", "refused", case_id=target.case_id,
                               details={"request": number, "reason": str(problem)[:120]})
        queue.clear(number)
        done.append((number, result))
    return done