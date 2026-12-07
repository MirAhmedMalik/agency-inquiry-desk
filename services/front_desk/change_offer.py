"""change_quote -> quote (rebuilt and verified) -> words + PDF -> reviewer -> two approvals:
the Owner's price (item change-<n>-price) and the offer message (item change-<n>). The offer
goes out only when BOTH are approved, then the client gets a code. Nothing is sent here
except through the approved tokens.
"""

import json
import re
from pathlib import Path

from services.front_desk.agents import output_reviewer, proposal_writer
from shared import pricing, proposal_pdf
from shared.a2a.results import decode_items
from shared.alerts import alert_if_needs_human
from shared.approval_queue import bundle
from shared.auth import Denied
from shared.config import _load
from shared.database import connect

SCHEMA = ("CREATE TABLE IF NOT EXISTS change_offers (case_id TEXT NOT NULL, change_no INTEGER"
          " NOT NULL, number INTEGER NOT NULL, price_number INTEGER NOT NULL, quote_hash TEXT"
          " NOT NULL, text TEXT NOT NULL, files TEXT NOT NULL, PRIMARY KEY (case_id, change_no))")
ITEM = re.compile(r"change-([0-9]+)")


class ChangeStore:
    def __init__(self, db_path):
        self.db_path = db_path
        with connect(db_path) as db:
            db.execute(SCHEMA)

    def put(self, case: str, change: int, *, number: int, price_number: int, quote_hash: str,
            text: str, attachments: tuple) -> None:
        with connect(self.db_path) as db:
            db.execute("INSERT OR REPLACE INTO change_offers VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (case, change, number, price_number, quote_hash, text,
                        json.dumps([str(p) for p in attachments])))

    def get(self, case: str, change: int) -> dict | None:
        with connect(self.db_path) as db:
            row = db.execute("SELECT number, price_number, quote_hash, text, files FROM"
                             " change_offers WHERE case_id = ? AND change_no = ?",
                             (case, change)).fetchone()
        if row is None:
            return None
        return {"number": row[0], "price_number": row[1], "quote_hash": row[2], "text": row[3],
                "attachments": tuple(Path(p) for p in json.loads(row[4]))}


class ChangeDesk:
    def __init__(self, desk, catalog, folder: Path):
        self.desk, self.catalog, self.folder = desk, catalog, folder
        self.store = ChangeStore(desk.intake.db_path)

    def run(self, case: str, body: dict) -> str:
        result = self.build(case, body)
        self.desk.audit.append("front_desk", "a2a.change_quote", result[:200], case_id=case)
        alert_if_needs_human(self.desk.intake.db_path, case, result, f"change {body['change']} offer")
        return result

    def build(self, case: str, body: dict) -> str:
        desk, catalog, change = self.desk, self.catalog, body["change"]
        try:
            items = decode_items(body["items"])
            quote = pricing.build_quote(catalog, items)
            pricing.verify(catalog, quote)  # same engine, same prices as the Back Office
        except (pricing.BadPrice, ValueError, KeyError) as problem:
            return f"needs human: quote {problem}"
        qhash = proposal_pdf.quote_hash(quote)
        old = self.store.get(case, change)
        if old and old["quote_hash"] == qhash:
            return "already queued"
        facts = desk.coordinator.cases.facts(case)
        business = (facts.get("business") or {}).get("value") or "your business"
        work = self.folder / "proposals" / case
        try:
            words, why = proposal_writer.write(desk.coordinator.strong_llm, case, business, quote)
            if words is None:
                return f"needs human: writer: {why}"
            pdf = proposal_pdf.build(
                proposal_pdf.content(catalog, quote, words, desk.queue.clock.now()),
                work / f"change-{change}-{qhash[:8]}.pdf")
            allowed = [i.text for i in quote.items] + (desk.brief(case) or {}).get("needs", [])
            verdict = output_reviewer.review(desk.coordinator.small_llm, case, allowed,
                                             [words.intro, *words.needs.values()])
        except Exception as error:  # a failed step means a human looks; the loop never dies
            return f"needs human: {type(error).__name__}: {str(error)[:120]}"
        if not verdict.passed:
            return "needs human: reviewer: " + "; ".join(verdict.problems)[:150]

        text = _load("discovery.toml")["email"]
        email = "\n".join([
            f"Subject: Your change offer [{case}]", text["greeting"], "",
            "Please find the offer for your change attached as a PDF. Read it, then reply with",
            "the code we send you if you want us to go ahead, or tell us what to change.",
            text["human_line"], "", text["ai_line"], text["sign"], ""])
        attachments = (pdf,)
        currency = catalog.price("currency")
        price_text = "\n".join([f"Price approval for change {change} of {case}"] + [
            f"{k}: {currency} {o.price:,} (never more than {currency} {o.high:,})"
            for k, o in quote.options.items()])
        reasons = tuple(line[:200] for line in [*body["flags"], *body["reviews"]]
                        if line != "none")
        price_number, _ = desk.queue.add("approve_price", case, f"change-{change}-price",
                                         price_text, {"system"}, reasons)
        number, _ = desk.queue.add("approve_outgoing", case, f"change-{change}",
                                   bundle(email, attachments), {"proposal_writer"})
        self.store.put(case, change, number=number, price_number=price_number,
                       quote_hash=qhash, text=email, attachments=attachments)
        return "queued: price and change offer"


def act_on_changes(client, queue, store: ChangeStore) -> list[tuple[int, str]]:
    """Send each change offer once, when BOTH approvals are ready."""
    ready = queue.ready()
    prices = {(t.case_id, t.item): (n, t, k) for n, t, k in ready if t.action == "approve_price"}
    done = []
    for number, target, token in ready:
        found = ITEM.fullmatch(target.item)
        if target.action != "approve_outgoing" or found is None:
            continue
        change = int(found.group(1))
        offer = store.get(target.case_id, change)
        if offer is None or offer["number"] != number:
            queue.clear(number)
            done.append((number, "stale change offer dropped"))
            continue
        price = prices.get((target.case_id, f"change-{change}-price"))
        if price is None:
            continue  # the Owner has not approved the price yet
        if price[0] != offer["price_number"]:
            queue.clear(price[0])  # an older price: never used for this offer
            continue
        try:
            client.send_offer(price[2], price[1], token, target, offer["text"],
                              offer["attachments"])
            result = "change offer sent"
        except (Denied, ValueError) as problem:
            result = f"refused: {problem}"
            queue.audit.append("sender", "ready_action", "refused", case_id=target.case_id,
                               details={"request": number, "reason": str(problem)[:120]})
        queue.clear(number)
        queue.clear(price[0])
        done.append((number, result))
    return done