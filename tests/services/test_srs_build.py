"""Free tests: the SRS is built once from the saved estimate; the AI is a stand-in."""

import json
import sqlite3
from dataclasses import asdict
from types import SimpleNamespace

from services.back_office.srs_build import build_srs
from shared.a2a.inbox import SCHEMA
from shared.database import connect
from tests.services.test_money import QUOTE
from tests.services.test_srs import CATALOG, WORDS, world  # noqa: F401  (pytest fixture)


class Results:
    def __init__(self):
        self.data = {"estimate": {"items": [asdict(i) for i in QUOTE.items]},
                     "reply": {"solution": "none"}, "risk2": {"flags": []}}

    def latest(self, case, kind):
        return self.data.get(kind)


def inbox(tmp_path):
    path = tmp_path / "back_office.db"
    raw = sqlite3.connect(path)
    raw.executescript(SCHEMA)
    raw.close()
    needs = ["Your business: A small cafe", "Your main goal: Get orders by phone"]
    with connect(path) as db:
        db.execute("INSERT INTO inbox (id, at, case_id, type, sender, body) VALUES"
                   " ('m1', 'x', 'C1', 'new_case_brief', 'front_desk', ?)",
                   (json.dumps({"summary": "s", "needs": needs}),))
    return path


def test_builds_version_one_once(world, tmp_path):
    office = SimpleNamespace(results=Results(), catalog=CATALOG, strong_llm=None)
    seen = []

    def write(llm, case, business, goal, quote):
        seen.append((business, goal))
        return WORDS, ""

    path = inbox(tmp_path)
    assert build_srs(office, world.flow, path, "C1", write) == "submitted"
    assert seen == [("A small cafe", "Get orders by phone")]
    assert world.flow.status("C1")["version"] == 1
    assert build_srs(office, world.flow, path, "C1", write).startswith("skipped")


def test_writer_failure_needs_a_human_and_saves_nothing(world, tmp_path):
    office = SimpleNamespace(results=Results(), catalog=CATALOG, strong_llm=None)
    result = build_srs(office, world.flow, inbox(tmp_path), "C1",
                       lambda *a: (None, "badly formed gap text"))
    assert result.startswith("needs human") and world.flow.status("C1")["state"] == "none"