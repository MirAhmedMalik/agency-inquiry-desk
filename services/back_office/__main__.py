"""Back Office service: answers case briefs, builds the SRS, retries failed messages."""

import asyncio

from mcp.client import Client

from mcp_servers.backends import pick_backends
from mcp_servers.handoff_server import HandoffTools, build_server
from services.back_office.after_deal import AfterDeal
from services.back_office.handoff import Handoff
from services.back_office.handoff_run import request_handoffs, run_handoff
from services.back_office.retry import retry_new
from services.back_office.change_pricing import price_open_changes, send_change_quotes
from services.back_office.questions_out import send_client_questions
from services.back_office.review_runner import run_reviews
from services.back_office.srs_rebuild import run_rebuilds
from shared.a2a.envelope import seal
from shared.a2a.transport import deliver
from services.back_office.work import build_back_office, build_flow, make_handler
from services.common import serve, url_of
from shared.a2a.messages import BACK, FRONT
from shared.audit import AuditLog
from shared.control import Control
from shared.database import data_dir
from shared.settings import load_settings

SECONDS = 30

if __name__ == "__main__":
    folder = data_dir(load_settings().app_env)
    office = build_back_office(folder, AuditLog(folder / "audit.db", folder / "audit.key"))
    flow, inbox_db = build_flow(folder, office.audit), folder / f"{BACK}.db"
    handoff = Handoff(flow, flow.queue)
    deal = AfterDeal(flow.db_path, flow.auth, office.catalog)
    # Real GitHub / Calendar only when their credentials exist (else the fakes); see pick_backends
    github, calendar = pick_backends()
    print(f"back office tools: github={github!r} calendar={calendar!r}", flush=True)
    tools = HandoffTools(flow.db_path, office.agents, office.audit, github, calendar)

    def make_client():
        return Client(build_server(tools))

    async def handoff_job(case, body):
        return await run_handoff(handoff, make_client, office.agents, case, body)

    def handler_for(private_key):
        return make_handler(private_key, url_of(FRONT), office, flow=flow, inbox_db=inbox_db,
                            handoff=handoff_job, deal=deal)

    async def work(private_key, folder, audit) -> None:
        handler = handler_for(private_key)

        async def send_cq(case_id: str, body: dict) -> str:
            wire = seal(private_key, message_type="change_quote", sender=BACK,
                        recipient=FRONT, case_id=case_id, body=body)
            return await deliver(url_of(FRONT), wire)

        async def send_q(case_id: str, body: dict) -> str:
            wire = seal(private_key, message_type="client_question", sender=BACK,
                        recipient=FRONT, case_id=case_id, body=body)
            return await deliver(url_of(FRONT), wire)

        control = Control(folder / "main.db")
        while True:
            try:
                await retry_new(inbox_db, handler, control, audit)
                await asyncio.to_thread(run_reviews, office, flow)
                await send_client_questions(flow, send_q)
                await asyncio.to_thread(run_rebuilds, office, flow, inbox_db, control.stopped)
                await asyncio.to_thread(request_handoffs, handoff, control.stopped)
                await asyncio.to_thread(price_open_changes, office, deal, control.stopped)
                await send_change_quotes(office, deal, send_cq)
            except Exception as error:  # the loop never dies
                audit.append("back_office", "error.loop", type(error).__name__)
            await asyncio.sleep(SECONDS)

    serve(BACK, handler_for, background=work)