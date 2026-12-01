"""The one-time AI check for step 10: SRS Writer, QA Reviewer (planted errors), Ops Review.

Without --yes it only prints the size of the run. FAKE data only.
"""

import dataclasses
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from services.back_office.agents import estimator, ops_review, qa_reviewer, srs_writer  # noqa: E402
from services.back_office.srs import model  # noqa: E402
from shared.audit import AuditLog  # noqa: E402
from shared.catalog import Catalog  # noqa: E402
from shared.database import create_database  # noqa: E402
from shared.llm import BadReply, LLMPaused  # noqa: E402
from shared.llm.factory import build_layer  # noqa: E402
from shared.pricing import Item, build_quote  # noqa: E402

CATALOG = Catalog()
QUOTE = build_quote(CATALOG, estimator.estimate(CATALOG, [
    Item("R1", "Customers see the food menu", "must", "covered", "SOL-01.D1"),
    Item("R2", "Customers order food for pick up", "must", "covered", "SOL-01.D2"),
    Item("R3", "Give reward points to regular guests", "nice", "gap"),
    Item("R4", "Customers book a table for a later date", "must", "gap"),
]))
GOOD_TEST = "After a guest pays for five orders, the guest sees one reward point added."
WORDS = {"gaps": {
    "R3": {"why": "Regular guests should come back.", "test": GOOD_TEST,
           "plain": "Your regular guests collect points."},
    "R4": {"why": "Guests plan their visits.",
           "test": "A guest picks a free table and a date, and the booking shows in the list.",
           "plain": "Guests can book a table for later."}},
    "assumptions": ["Points never expire."], "open_questions": []}


def srs(words=WORDS):
    return model.build(CATALOG, QUOTE, 1, "A small cafe", "Get orders by phone", words, [])


def planted(name):
    """SRS errors the CODE checks cannot see: only reading can find them."""
    words = json.loads(json.dumps(WORDS))
    if name == "contradiction":
        words["gaps"]["R4"]["test"] = ("A guest cannot book a table for a later date; "
                                       "bookings are only allowed for the same day.")
    elif name == "missing_dependency":
        words["gaps"]["R4"]["test"] = ("A guest sees the booking confirmed after the cafe's "
                                       "bank has approved the guest's card payment.")
    elif name == "cannot_fail":
        words["gaps"]["R3"]["test"] = ("The reward points screen exists in the system for "
                                       "every single guest.")
    return srs(words)


class Paced:
    def __init__(self, layer):
        self.layer, self.calls = layer, 0

    def complete(self, request):
        for attempt in range(3):
            time.sleep(6)
            try:
                self.calls += 1
                return self.layer.complete(request)
            except LLMPaused:
                if attempt == 2:
                    raise
                self.layer._resting.clear()
                time.sleep(30)


def main() -> None:
    names = ["clean", "contradiction", "missing_dependency", "cannot_fail"]
    print(f"{1 + len(names) + 1} AI calls planned (more only if retried). "
          "Free tier: expected cost 0 USD.")
    if "--yes" not in sys.argv:
        print("Nothing was sent. Add --yes to run.")
        return
    work = Path(tempfile.mkdtemp(prefix="srs-check-"))
    create_database(work / "main.db")
    audit = AuditLog.create(work / "audit.db", work / "audit.key")
    layers = {s: Paced(build_layer(work / "main.db", audit, s, mode="record"))
              for s in ("writer", "reviewer", "strong")}
    out = ROOT / "docs" / "results" / "srs_first_check.json"
    out.parent.mkdir(exist_ok=True)
    saved = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {"results": {}}
    wanted = [a for a in sys.argv[1:] if a != "--yes"]

    def record(label, outcome):
        print(label, json.dumps(outcome), flush=True)
        saved["results"][label] = outcome
        out.write_text(json.dumps(saved, indent=2) + "\n", encoding="utf-8")

    def run(label, job):
        if wanted and label not in wanted:
            return
        try:
            record(label, job())
        except (BadReply, LLMPaused) as error:
            record(label, {"error": f"{type(error).__name__}: {error}"})

    def writer():
        words, why = srs_writer.write(layers["writer"], "C-1", "A small cafe", "Get orders",
                                      QUOTE)
        return {"accepted_by_code": words is not None, "why": why, "words": words}

    run("writer", writer)
    for name in names:
        def reviewer(name=name):
            found = qa_reviewer.review(layers["strong"], "C-2", planted(name), QUOTE, CATALOG)
            ai = [p for p in found if p.source == "ai"]
            code = [p for p in found if p.source == "code"]
            return {"planted": name, "ai_problems": [dataclasses.asdict(p) for p in ai],
                    "code_problems": [p.text for p in code],
                    "caught": bool(ai) if name != "clean" else not ai}
        run(f"qa {name}", reviewer)

    def ops():
        questions = ops_review.review(layers["strong"], "C-3", srs())
        return {"questions": None if questions is None else [dataclasses.asdict(q)
                                                              for q in questions]}

    run("ops", ops)
    tally = {}
    for r in audit.read(viewer="check"):
        if r["action"] == "llm.call":
            key = f"{json.loads(r['versions'])['model']} {r['result']}"
            tally[key] = tally.get(key, 0) + 1
    print(f"AI calls: {sum(x.calls for x in layers.values())}. By model: {tally}")
    print("errors:", sorted({json.loads(r["versions"])["model"] + " " + r["details"]
                             for r in audit.read(viewer="check")
                             if r["result"] == "provider error"}))


if __name__ == "__main__":
    main()
