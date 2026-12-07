"""The real Back Office answer to a confirmed case brief (step 14 wiring).

Risk check 1, translation and matching, the estimate and price checks, and risk
check 2 (budget against price). Prices stay in code; the reply carries only
checked lines. A brief already answered is answered again from the saved reply,
so a repeated message never runs the agents twice.
"""

import asyncio
from dataclasses import asdict
from pathlib import Path

from services.back_office.agents import budget, estimator
from cryptography.fernet import Fernet

from services.back_office.pipeline import BackOffice, Results
from services.back_office.srs.flow import SrsFlow
from services.back_office.change_in import accept_change
from services.back_office.questions_out import accept_answer
from services.back_office.srs_approval import accept_client, accept_internal, plain_body
from services.back_office.srs_build import build_srs
from shared.approval_queue import ApprovalQueue
from shared.a2a.envelope import seal
from shared.a2a.messages import BACK, FRONT
from shared.a2a.results import encode_items, encode_rows
from shared.a2a.transport import deliver
from shared.alerts import alert_if_needs_human, raise_alert
from shared.auth.agents import AgentAuth
from shared.auth.approvals import Approvals
from shared.auth.staff import StaffAuth
from shared.catalog import Catalog
from shared.llm.factory import build_layer
from shared.pricing import Item, build_quote

LABELS = {"covered", "configurable", "gap", "not_possible"}


def answer_brief(office: BackOffice, case_id: str, summary: str, needs: list[str]) -> dict | None:
    """The checked reply, or None when a human must take over (already logged)."""
    saved = office.results.latest(case_id, "reply")
    if saved is not None:
        return saved
    flags = office.risk_check(case_id, summary, needs)
    result = office.match(case_id, summary, needs)
    if result is None:
        return None
    kinds = {r["id"]: r["kind"]
             for r in office.results.latest(case_id, "matching")["requirements"]}
    items = [Item(m.req, m.text, kinds.get(m.req, "must"), m.label, m.proof)
             for m in result.matches]
    if not items or any(i.label not in LABELS for i in items):
        office.audit.append("matching", "labels", "needs human", case_id=case_id)
        return None
    items = estimator.estimate(office.catalog, items)
    quote = build_quote(office.catalog, items)
    reviews = estimator.review(office.catalog, items)
    budget_text = " ".join(n for n in needs if "budget" in n.lower())
    flags2 = budget.check_budget(budget_text, quote)  # risk check 2
    office.results.save(case_id, "risk2", {"flags": [asdict(f) for f in flags2]})
    office.results.save(case_id, "estimate", {"items": [asdict(i) for i in items],
                                              "reviews": [asdict(r) for r in reviews]})
    reply = {"solution": result.solution or "none", "items": encode_items(items),
             "flags": encode_rows([*flags, *flags2][:20]), "reviews": encode_rows(reviews[:10])}
    office.results.save(case_id, "reply", reply)
    office.audit.append("back_office", "answer_brief", "ready", case_id=case_id,
                        details={"items": len(items), "flags": len(flags) + len(flags2),
                                 "reviews": len(reviews)})
    return reply


def make_handler(private_key, front_url: str, office: BackOffice, send=deliver, clock=None,
                 flow=None, inbox_db=None, handoff=None, deal=None):
    async def handle(content: dict) -> None:
        if content["type"] == "change_request" and deal is not None:
            case = content["case_id"]
            result = await asyncio.to_thread(accept_change, deal, case, content["body"])
            office.audit.append("back_office", "change_request", result[:100], case_id=case)
            return
        if content["type"] == "approval_result" and content["body"]["item"] == "handoff" \
                and handoff is not None:
            case = content["case_id"]
            result = await handoff(case, content["body"])
            office.audit.append("back_office", "handoff", result[:100], case_id=case)
            return
        if content["type"] == "approval_result" and content["body"]["item"] == "srs" \
                and flow is not None:
            case = content["case_id"]
            result = await asyncio.to_thread(accept_internal, flow, case, content["body"])
            office.audit.append("back_office", "approval_result", result[:100], case_id=case)
            if flow.status(case)["state"] == "client_approval":
                body = await asyncio.to_thread(plain_body, flow, case)
                if body is None:
                    raise_alert(flow.db_path, "needs_human", f"{case}: the plain SRS is too long to send")
                    office.audit.append("back_office", "srs_plain", "needs human: too long",
                                        case_id=case)
                    return
                wire = seal(private_key, message_type="srs_plain", sender=BACK, recipient=FRONT,
                            case_id=case, clock=clock, body=body)
                if await send(front_url, wire) != "accepted":
                    raise RuntimeError("Front Desk did not accept srs_plain")
            return
        if content["type"] == "client_answer" and flow is not None:
            case = content["case_id"]
            result = await asyncio.to_thread(accept_answer, flow, case, content["body"])
            office.audit.append("back_office", "client_answer", result[:100], case_id=case)
            return
        if content["type"] == "srs_client_approved" and flow is not None:
            case = content["case_id"]
            result = await asyncio.to_thread(accept_client, flow, case, content["body"])
            office.audit.append("back_office", "srs_client_approved", result[:100], case_id=case)
            return
        if content["type"] == "offer_accepted" and flow is not None:
            case = content["case_id"]
            result = await asyncio.to_thread(build_srs, office, flow, inbox_db, case)
            office.audit.append("back_office", "build_srs", result[:100], case_id=case)
            main_db = getattr(flow, "db_path", None)
            if main_db is not None:
                alert_if_needs_human(main_db, case, result, "SRS build")
            version = flow.status(case)["version"]
            if version < 1:
                return  # a human must look (logged above)
            wire = seal(private_key, message_type="srs_ready", sender=BACK, recipient=FRONT,
                        case_id=case, clock=clock,
                        body={"document_id": case, "srs_version": version})
            if await send(front_url, wire) != "accepted":
                raise RuntimeError("Front Desk did not accept srs_ready")
            return
        if content["type"] != "new_case_brief":
            # approvals, client answers and change requests are wired in piece 5b. Until
            # then the message stays "new" in the inbox, so nothing (and no token) is lost.
            raise RuntimeError("this message type is not wired yet")
        case, body = content["case_id"], content["body"]
        version = body.get("brief_version", 1)
        key = case if version == 1 else f"{case}-b{version}"  # own saved answer per brief version
        reply = await asyncio.to_thread(answer_brief, office, key, body["summary"],
                                        body["needs"])
        if reply is None:
            main_db = getattr(office.results, "db_path", None)
            if main_db is not None:
                raise_alert(main_db, "needs_human",
                            f"{case}: brief {version}: matching or labels need a human")
            return
        wire = seal(private_key, message_type="matching_result", sender=BACK, recipient=FRONT,
                    case_id=case, clock=clock, body=reply)
        if await send(front_url, wire) != "accepted":
            raise RuntimeError("Front Desk did not accept the result")

    return handle


def build_flow(folder: Path, audit) -> SrsFlow:
    main, key = folder / "main.db", folder / "field.key"
    auth = StaffAuth(main, key, audit)
    return SrsFlow(main, auth, ApprovalQueue(Approvals(auth), Fernet(key.read_bytes())))


def build_back_office(folder: Path, audit) -> BackOffice:
    main, key = folder / "main.db", folder / "field.key"
    approvals = Approvals(StaffAuth(main, key, audit))
    return BackOffice(Results(main), Catalog(), AgentAuth(approvals, audit), audit,
                      build_layer(main, audit, "small"), build_layer(main, audit, "strong"))