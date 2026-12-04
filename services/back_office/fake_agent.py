"""Stand-in for the Back Office agents until they are built (step 7 on)."""

from shared.a2a.envelope import seal
from shared.a2a.messages import BACK, FRONT
from shared.a2a.transport import deliver


def make_handler(private_key, front_url: str, send=deliver, clock=None):
    async def handle(content: dict) -> None:
        if content["type"] != "new_case_brief":
            return
        reply = seal(private_key, message_type="matching_result", sender=BACK, recipient=FRONT,
                     case_id=content["case_id"], clock=clock,
                     body={"solution": "none",
                           "items": ["R1|must|gap||0.0,0.0,0.0|||FAKE requirement (test only)"],
                           "flags": ["none"], "reviews": ["none"]})
        if await send(front_url, reply) != "accepted":
            raise RuntimeError("Front Desk did not accept the reply")

    return handle
