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
from services.back_office.pipeline import BackOffice, Results
from shared.a2a.envelope import seal
from shared.a2a.messages import BACK, FRONT
from shared.a2a.results import encode_items, encode_rows
from shared.a2a.transport import deliver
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


def make_handler(private_key, front_url: str, office: BackOffice, send=deliver, clock=None):
    async def handle(content: dict) -> None:
        if content["type"] != "new_case_brief":
            return  # approvals, client answers and change requests: next wiring pieces
        case, body = content["case_id"], content["body"]
        reply = await asyncio.to_thread(answer_brief, office, case, body["summary"],
                                        body["needs"])
        if reply is None:
            return
        wire = seal(private_key, message_type="matching_result", sender=BACK, recipient=FRONT,
                    case_id=case, clock=clock, body=reply)
        if await send(front_url, wire) != "accepted":
            raise RuntimeError("Front Desk did not accept the result")

    return handle


def build_back_office(folder: Path, audit) -> BackOffice:
    main, key = folder / "main.db", folder / "field.key"
    approvals = Approvals(StaffAuth(main, key, audit))
    return BackOffice(Results(main), Catalog(), AgentAuth(approvals, audit), audit,
                      build_layer(main, audit, "small"), build_layer(main, audit, "strong"))