"""matching_result -> quote (rebuilt and verified) -> sheet + words + PDF -> reviewer
-> two approvals in the queue (price for the Owner, offer message). Nothing is sent here.
"""

import asyncio
from pathlib import Path

from services.front_desk.agents import output_reviewer, proposal_writer
from services.front_desk.offers import OfferStore
from shared import pricing, proposal_pdf, sheets
from shared.a2a.results import decode_items
from shared.alerts import alert_if_needs_human
from shared.approval_queue import bundle
from shared.config import _load


class ProposalDesk:
    def __init__(self, desk, catalog, folder: Path):
        self.desk, self.catalog, self.folder = desk, catalog, folder
        self.store = OfferStore(desk.intake.db_path)

    def run(self, case: str, body: dict) -> str:
        result = self.build(case, body)
        self.desk.audit.append("front_desk", "a2a.matching_result", result[:200], case_id=case)
        alert_if_needs_human(self.desk.intake.db_path, case, result, "offer")
        return result

    def build(self, case: str, body: dict) -> str:
        desk, catalog = self.desk, self.catalog
        try:
            items = decode_items(body["items"])
            quote = pricing.build_quote(catalog, items)
            pricing.verify(catalog, quote)  # same engine, same prices as the Back Office
        except (pricing.BadPrice, ValueError, KeyError) as problem:
            return f"needs human: quote {problem}"
        qhash = proposal_pdf.quote_hash(quote)
        old = self.store.get(case)
        if old and old["quote_hash"] == qhash:
            return "already queued"
        facts = desk.coordinator.cases.facts(case)
        business = (facts.get("business") or {}).get("value") or "your business"
        work = self.folder / "proposals" / case
        try:
            sheet = ()
            if body["solution"] != "none":
                sheet = (sheets.build(catalog, body["solution"], work),)
            words, why = proposal_writer.write(desk.coordinator.strong_llm, case, business, quote)
            if words is None:
                return f"needs human: writer: {why}"
            pdf = proposal_pdf.build(
                proposal_pdf.content(catalog, quote, words, desk.queue.clock.now()),
                work / f"offer-{qhash[:8]}.pdf")
            allowed = [i.text for i in quote.items] + (desk.brief(case) or {}).get("needs", [])
            verdict = output_reviewer.review(desk.coordinator.small_llm, case, allowed,
                                             [words.intro, *words.needs.values()])
        except Exception as error:  # a failed step means a human looks; the loop never dies
            return f"needs human: {type(error).__name__}: {str(error)[:120]}"
        if not verdict.passed:
            return "needs human: reviewer: " + "; ".join(verdict.problems)[:150]

        text = _load("discovery.toml")["email"]
        email = "\n".join([
            f"Subject: Your offer [{case}]", text["greeting"], "",
            "Please find your offer attached as a PDF. Read it, then reply with any questions.",
            text["human_line"], "", text["ai_line"], text["sign"], ""])
        attachments = (pdf, *sheet)
        currency = catalog.price("currency")
        price_text = "\n".join([f"Price approval for {case}"] + [
            f"{k}: {currency} {o.price:,} (never more than {currency} {o.high:,})"
            for k, o in quote.options.items()])
        reasons = tuple(line[:200] for line in [*body["flags"], *body["reviews"]]
                        if line != "none")
        price_number, _ = desk.queue.add("approve_price", case, "price", price_text,
                                         {"system"}, reasons)
        number, _ = desk.queue.add("approve_outgoing", case, "offer", bundle(email, attachments),
                                   {"proposal_writer"})
        self.store.put(case, number=number, price_number=price_number, quote_hash=qhash,
                       text=email, attachments=attachments)
        return "queued: price and offer"


def make_handler(holder: dict):
    async def handle(content: dict) -> None:
        if content["type"] not in ("matching_result", "srs_plain", "client_question",
                                   "change_quote"):
            return  # srs_ready and client_question: later pieces
        for _ in range(60):  # the work loop builds the desk a moment after start-up
            if "proposal" in holder:
                break
            await asyncio.sleep(0.5)
        else:
            raise RuntimeError("Front Desk is still starting")
        worker = {"srs_plain": holder["plain"], "client_question": holder["questions"],
                  "change_quote": holder["changes"]}.get(content["type"], holder["proposal"])
        await asyncio.to_thread(worker.run, content["case_id"], content["body"])

    return handle