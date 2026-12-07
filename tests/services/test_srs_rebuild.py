"""Free tests: a sent-back SRS is rebuilt once, with the reason; failures are handled safely."""

import sqlite3
from types import SimpleNamespace

import pytest

from services.back_office import srs_rebuild as r
from shared.auth import Denied


class Audit:
    def __init__(self):
        self.rows = []

    def append(self, *args, **kwargs):
        self.rows.append(args)


class Flow:
    def __init__(self, tmp_path, state="drafting", version=1):
        self.db_path = tmp_path / "m.db"
        raw = sqlite3.connect(self.db_path)
        raw.execute("CREATE TABLE srs_flow (case_id TEXT, state TEXT, version INTEGER)")
        raw.execute("INSERT INTO srs_flow VALUES ('C1', ?, ?)", (state, version))
        raw.commit()
        raw.close()
        self.submitted = []

    def status(self, case):
        return {"state": "drafting", "version": 1, "note": "CSE: R3 is not testable"}

    def submit(self, case, document, previous):
        self.submitted.append((document, previous))
        return ["R3"]


class Results:
    def latest(self, case, kind):
        return {"reply": {"solution": "none"}, "risk2": {"flags": []}}[kind]


@pytest.fixture(autouse=True)
def stand_ins(monkeypatch):
    monkeypatch.setattr(r, "_load", lambda flow, case, version: "OLD")
    monkeypatch.setattr(r, "_quote", lambda office, case: "QUOTE")
    monkeypatch.setattr(r, "_facts", lambda db, case, version=1: ("A cafe", "Phone orders"))
    monkeypatch.setattr(r.model, "build", lambda *a, **k: ("NEW", a[2]))
    monkeypatch.setattr(r.qa_reviewer, "code_checks", lambda *a: [])


def office():
    return SimpleNamespace(results=Results(), strong_llm=None, catalog=None, audit=Audit())


def test_rebuilds_once_and_gives_the_reason_to_the_writer(tmp_path):
    flow, seen = Flow(tmp_path), []

    def write(llm, case, business, goal, quote, problems):
        seen.append(problems)
        return {"gaps": {}}, ""

    first = r.run_rebuilds(office(), flow, "x", write=write)
    assert first == [("C1", "version 2 submitted (1 changed)")]
    assert r.run_rebuilds(office(), flow, "x", write=write) == []
    assert seen == [["CSE: R3 is not testable"]]
    assert flow.submitted == [(("NEW", 2), "OLD")]


def test_unusable_writer_answer_goes_to_a_human_and_is_not_repeated(tmp_path):
    flow = Flow(tmp_path)
    write = lambda *a: (None, "badly formed gap text")  # noqa: E731
    assert r.run_rebuilds(office(), flow, "x", write=write)[0][1].startswith("needs human")
    assert r.run_rebuilds(office(), flow, "x", write=write) == [] and flow.submitted == []


def test_a_failed_call_is_retried(tmp_path):
    flow = Flow(tmp_path)

    def broken(*a):
        raise RuntimeError("no AI")

    assert r.run_rebuilds(office(), flow, "x", write=broken) == [("C1", "failed: RuntimeError")]
    ok = lambda *a: ({"gaps": {}}, "")  # noqa: E731
    assert r.run_rebuilds(office(), flow, "x", write=ok)[0][1].startswith("version 2")


def test_stopped_and_other_states_are_left_alone(tmp_path):
    never = lambda *a: (_ for _ in ()).throw(AssertionError("must not run"))  # noqa: E731
    assert r.run_rebuilds(office(), Flow(tmp_path), "x", stopped=lambda c: True, write=never) == []
    other = tmp_path / "o"
    other.mkdir()
    assert r.run_rebuilds(office(), Flow(other, state="qa"), "x", write=never) == []


def test_code_problems_are_not_submitted(tmp_path, monkeypatch):
    monkeypatch.setattr(r.qa_reviewer, "code_checks",
                        lambda *a: [SimpleNamespace(text="price mismatch")])
    flow = Flow(tmp_path)
    result = r.run_rebuilds(office(), flow, "x", write=lambda *a: ({"gaps": {}}, ""))
    assert result[0][1].startswith("needs human") and flow.submitted == []


def test_a_refusal_from_the_flow_skips_and_does_not_mark(tmp_path):
    flow = Flow(tmp_path)

    def denied(*a):
        raise Denied("stopped")

    assert r.run_rebuilds(office(), flow, "x", write=denied)[0][1].startswith("skipped")
    assert r.run_rebuilds(office(), flow, "x", write=lambda *a: ({"gaps": {}}, ""))