"""Front Desk service: receives signed messages and runs its own work loop."""

import asyncio

from services.back_office.retry import retry_new
from services.common import serve, url_of
from services.front_desk.loop import build_front_desk
from services.front_desk.change_offer import ChangeDesk
from services.front_desk.plain_srs import PlainSrs
from services.front_desk.proposal import ProposalDesk, make_handler
from shared.a2a.envelope import seal
from shared.a2a.messages import BACK, FRONT
from shared.a2a.transport import deliver
from shared.catalog import Catalog
from shared.config import _load
from shared.control import Control

holder: dict = {}
RETRY = {"matching_result", "srs_plain", "client_question", "change_quote"}


async def work(private_key, folder, audit) -> None:
    async def send_brief(case_id: str, body: dict) -> str:
        wire = seal(private_key, message_type="new_case_brief", sender=FRONT, recipient=BACK,
                    case_id=case_id, body=body)
        return await deliver(url_of(BACK), wire)

    async def send_approval(case_id: str, body: dict) -> str:
        wire = seal(private_key, message_type="approval_result", sender=FRONT, recipient=BACK,
                    case_id=case_id, body=body)
        return await deliver(url_of(BACK), wire)

    async def send_accepted(case_id: str, body: dict) -> str:
        wire = seal(private_key, message_type="offer_accepted", sender=FRONT, recipient=BACK,
                    case_id=case_id, body=body)
        return await deliver(url_of(BACK), wire)

    async def send_srs_ok(case_id: str, body: dict) -> str:
        wire = seal(private_key, message_type="srs_client_approved", sender=FRONT, recipient=BACK,
                    case_id=case_id, body=body)
        return await deliver(url_of(BACK), wire)

    async def send_answer(case_id: str, body: dict) -> str:
        wire = seal(private_key, message_type="client_answer", sender=FRONT, recipient=BACK,
                    case_id=case_id, body=body)
        return await deliver(url_of(BACK), wire)

    async def send_change(case_id: str, body: dict) -> str:
        wire = seal(private_key, message_type="change_request", sender=FRONT, recipient=BACK,
                    case_id=case_id, body=body)
        return await deliver(url_of(BACK), wire)

    desk = build_front_desk(folder, audit, send_brief, send_approval, send_accepted, send_srs_ok,
                            send_answer, send_change)
    holder["plain"] = PlainSrs(desk)
    holder["questions"] = desk.questions
    holder["changes"] = ChangeDesk(desk, Catalog(), folder)
    holder["proposal"] = ProposalDesk(desk, Catalog(), folder)
    seconds = _load("front_desk.toml")["loop"]["seconds"]
    control = Control(folder / "main.db")
    approver = None
    from services.front_desk.followup import FollowUp
    followup = FollowUp(desk.intake, folder / "mail" / "outbox")
    import time as _time
    from shared.management.watchdog import Watchdog
    watchdog, watchdog_last = Watchdog(folder / "main.db", audit), 0.0
    from shared.management import retention
    retention_last = -1e9
    from shared.settings import load_settings
    if load_settings().app_env == "test":  # scripted test approver: test mode only (spec 26.2)
        from shared.scripted_approver import ScriptedApprover
        approver = ScriptedApprover.open("test", folder, desk.queue.approvals.auth, desk.queue)
    while True:
        try:
            if approver is not None:
                await asyncio.to_thread(approver.run_once)
            await desk.tick()
            await asyncio.to_thread(followup.run)  # reminders day 3 / 7, On hold after day 14
            if _time.monotonic() - watchdog_last >= 60:  # cost, errors, attacks, stuck cases, silent agents
                watchdog_last = _time.monotonic()
                await asyncio.to_thread(watchdog.run)
            if _time.monotonic() - retention_last >= 3600:  # cleanup of expired data, at most weekly (spec 16.2)
                retention_last = _time.monotonic()
                await asyncio.to_thread(retention.run_if_due, folder / "main.db", folder / "mail", audit)
            await retry_new(folder / f"{FRONT}.db", make_handler(holder), control, audit,
                            types=RETRY)
        except Exception as error:  # the loop never dies; the Watchdog counts these
            audit.append("front_desk", "error.loop", type(error).__name__)
        await asyncio.sleep(seconds)


if __name__ == "__main__":
    serve(FRONT, lambda private_key: make_handler(holder), background=work)