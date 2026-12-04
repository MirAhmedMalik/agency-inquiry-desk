"""Free tests for the Back Office answer. The AI agents are stand-ins."""

from services.back_office.agents.matching import Match, Result
from services.back_office.pipeline import Results
from services.back_office.work import answer_brief
from shared.a2a.messages import check_body
from shared.a2a.results import decode_items
from shared.catalog import Catalog

REQS = [{"id": "R1", "text": "Show the food menu", "kind": "must"},
        {"id": "R2", "text": "Track delivery riders live on a map", "kind": "nice"}]


class Log:
    def __init__(self):
        self.events = []

    def append(self, *args, **kwargs):
        self.events.append(args)


class Office:
    def __init__(self, tmp, label="gap"):
        self.results, self.catalog, self.audit = Results(tmp / "main.db"), Catalog(), Log()
        self.label, self.calls = label, 0

    def risk_check(self, case, summary, needs):
        return []

    def match(self, case, summary, needs):
        self.calls += 1
        self.results.save(case, "matching", {"requirements": REQS})
        return Result((Match("R1", REQS[0]["text"], "covered", "SOL-01.D1", "menu", "fits"),
                       Match("R2", REQS[1]["text"], self.label, "", "", "new work")), "SOL-01")


def test_brief_gets_checked_reply_with_estimated_gap(tmp_path):
    office = Office(tmp_path)
    reply = answer_brief(office, "C-1", "A bakery", ["Business: bakery", "Budget: 300000 PKR"])
    check_body("matching_result", reply)
    items = decode_items(reply["items"])
    assert reply["solution"] == "SOL-01"
    assert [(i.req, i.kind, i.label) for i in items] == [("R1", "must", "covered"),
                                                          ("R2", "nice", "gap")]
    assert items[1].hours != (0.0, 0.0, 0.0)  # the gap was estimated by code


def test_repeated_brief_never_runs_the_agents_twice(tmp_path):
    office = Office(tmp_path)
    first = answer_brief(office, "C-1", "A bakery", ["Business: bakery"])
    assert answer_brief(office, "C-1", "A bakery", ["Business: bakery"]) == first
    assert office.calls == 1


def test_unknown_label_goes_to_a_human(tmp_path):
    office = Office(tmp_path, label="needs_human_check")
    assert answer_brief(office, "C-1", "A bakery", ["Business: bakery"]) is None
    assert ("matching", "labels", "needs human") in office.audit.events