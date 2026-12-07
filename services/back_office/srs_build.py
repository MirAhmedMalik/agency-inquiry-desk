"""offer_accepted -> SRS version 1 (words by the SRS Writer, everything else by code),
checked by the code checks, saved in the SRS flow. Humans review it next (CSE, Approver).
Only the first version is built here; rebuilds after a rejection come later.
"""

import json

from services.back_office.agents import qa_reviewer, srs_writer
from services.back_office.srs import model
from services.back_office.brief_key import newest_key
from shared.database import connect
from shared.pricing import Item, build_quote


def _quote(office, case):
    saved = office.results.latest(newest_key(office, case)[0], "estimate")
    items = [Item(i["req"], i["text"], i["kind"], i["label"], i["proof"], tuple(i["hours"]),
                  i["confidence"], tuple(i["evidence"])) for i in saved["items"]]
    return build_quote(office.catalog, items)


def _facts(inbox_db, case, version: int = 1) -> tuple[str, str]:
    """Business and goal, from the confirmed brief the Front Desk sent."""
    with connect(inbox_db) as db:
        rows = db.execute("SELECT body FROM inbox WHERE case_id = ? AND type = 'new_case_brief'"
                          " ORDER BY rowid", (case,)).fetchall()
    bodies = [json.loads(r[0]) for r in rows]
    chosen = next((b for b in bodies if b.get("brief_version", 1) == version),
                  bodies[0] if bodies else None)
    needs = chosen["needs"] if chosen else []
    found = {}
    for key, label in (("business", "Your business: "), ("goal", "Your main goal: ")):
        found[key] = next((n[len(label):] for n in needs if n.startswith(label)), "")
    return found["business"] or "the client's business", found["goal"] or "the client's goal"


def build_srs(office, flow, inbox_db, case: str, write=srs_writer.write) -> str:
    if flow.status(case)["state"] != "none":
        return "skipped: an SRS already exists"
    try:
        quote = _quote(office, case)
    except Exception as error:
        return f"needs human: quote {type(error).__name__}"
    business, goal = _facts(inbox_db, case, newest_key(office, case)[1])
    words, why = write(office.strong_llm, case, business, goal, quote)
    if words is None:
        return f"needs human: writer: {why}"
    key = newest_key(office, case)[0]
    reply = office.results.latest(key, "reply") or {}
    flags = (office.results.latest(key, "risk2") or {}).get("flags", [])
    risks = [" ".join(str(v) for v in f.values())[:300] for f in flags]
    solution = reply.get("solution", "none")
    document = model.build(office.catalog, quote, 1, business, goal, words, risks,
                           "" if solution == "none" else solution)
    problems = qa_reviewer.code_checks(document, quote, office.catalog)
    if problems:
        return "needs human: " + "; ".join(p.text for p in problems)[:150]
    flow.submit(case, document)
    return "submitted"