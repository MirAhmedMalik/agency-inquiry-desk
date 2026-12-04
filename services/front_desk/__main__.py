"""Front Desk service: receives signed messages and runs its own work loop."""

import asyncio

from services.common import serve, url_of
from services.front_desk.loop import build_front_desk
from shared.a2a.envelope import seal
from shared.a2a.messages import BACK, FRONT
from shared.a2a.transport import deliver
from shared.config import _load


async def work(private_key, folder, audit) -> None:
    async def send_brief(case_id: str, body: dict) -> str:
        wire = seal(private_key, message_type="new_case_brief", sender=FRONT, recipient=BACK,
                    case_id=case_id, body=body)
        return await deliver(url_of(BACK), wire)

    desk = build_front_desk(folder, audit, send_brief)
    seconds = _load("front_desk.toml")["loop"]["seconds"]
    while True:
        try:
            await desk.tick()
        except Exception as error:  # the loop never dies; the Watchdog counts these
            audit.append("front_desk", "error.loop", type(error).__name__)
        await asyncio.sleep(seconds)


if __name__ == "__main__":
    serve(FRONT, lambda private_key: None, background=work)