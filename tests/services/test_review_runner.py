"""Free tests: each SRS version gets each AI review once; failures are retried."""

import sqlite3
from types import SimpleNamespace

import pytest

from services.back_office import review_runner as r
from shared.auth import Denied


class Audit:
    def __init__(self):
        self.rows = []

    def append(self, *args, **kwargs):
        self.rows.append(args)


class Flow:
    def __init__(self, tmp_path, state, version=1):
        self.db_path = tmp_path / "m.db"
        raw = sqlite3.connect(self.db_path)
        raw.execute("CREATE TABLE srs_flow (case_id TEXT, state TEXT, version INTEGER)")
        raw.execute("INSERT INTO srs_flow VALUES ('C1', ?, ?)", (state, version))
        raw.commit()
        raw.close()
        self.calls = []

    def record_qa(self, case, problems):
        self.calls.append(("qa", problems))
        return "qa_clean"

    def record_ops(self, case, questions):
        self.calls.append(("ops", questions))
        return [1] * len(questions)


@pytest.fixture(autouse=True)
def stand_in(monkeypatch):
    monkeypatch.setattr(r, "_load", lambda flow, case, version: "SRS")


OFFICE = lambda: SimpleNamespace(strong_llm=None, catalog=None, audit=Audit())  # noqa: E731
QUOTE = lambda office, case: "QUOTE"  # noqa: E731


def test_qa_runs_once_per_version(tmp_path):
    flow, office, seen = Flow(tmp_path, "qa"), OFFICE(), []

    def qa(llm, case, srs, quote, catalog):
        seen.append((srs, quote))
        return []

    assert r.run_reviews(office, flow, qa=qa, quote_of=QUOTE) == [("C1", "qa: 0 problems -> qa_clean")]
    assert r.run_reviews(office, flow, qa=qa, quote_of=QUOTE) == []
    assert seen == [("SRS", "QUOTE")] and flow.calls == [("qa", [])]


def test_ops_questions_are_saved(tmp_path):
    flow = Flow(tmp_path, "ops")
    result = r.run_reviews(OFFICE(), flow, ops=lambda llm, case, srs: ["q1", "q2"])
    assert result == [("C1", "ops: 2 questions saved")] and flow.calls == [("ops", ["q1", "q2"])]


def test_unreadable_ops_answer_needs_a_human_and_is_not_repeated(tmp_path):
    flow, office = Flow(tmp_path, "ops"), OFFICE()
    first = r.run_reviews(office, flow, ops=lambda *a: None)
    assert "human" in first[0][1] and flow.calls == []
    assert r.run_reviews(office, flow, ops=lambda *a: None) == []


def test_a_failed_call_is_retried(tmp_path):
    flow, office = Flow(tmp_path, "qa"), OFFICE()

    def broken(*a):
        raise RuntimeError("no AI")

    assert r.run_reviews(office, flow, qa=broken, quote_of=QUOTE) == [("C1", "failed: RuntimeError")]
    assert r.run_reviews(office, flow, qa=lambda *a: [], quote_of=QUOTE)[0][1].startswith("qa:")


def test_a_stopped_case_is_skipped_and_not_marked(tmp_path):
    flow = Flow(tmp_path, "qa")

    def stopped(*a):
        raise Denied("stopped")

    assert r.run_reviews(OFFICE(), flow, qa=stopped, quote_of=QUOTE)[0][1].startswith("skipped")
    assert r.run_reviews(OFFICE(), flow, qa=lambda *a: [], quote_of=QUOTE)[0][1].startswith("qa:")