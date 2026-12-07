"""Free tests: one handoff request per SRS version; the approved token runs the handoff once."""

import asyncio
import sqlite3
from types import SimpleNamespace

import pytest

from services.back_office import handoff_run as h
from services.back_office import work
from shared.auth import Denied

BODY = {"item": "handoff", "item_version": 1, "decision": "approved", "approval_token": "tok"}


class Flow:
    def __init__(self, tmp_path, rows, ok=True, state="ready"):
        self.db_path = tmp_path / "m.db"
        raw = sqlite3.connect(self.db_path)
        raw.execute("CREATE TABLE IF NOT EXISTS srs_flow (case_id TEXT, state TEXT,"
                    " version INTEGER)")
        raw.executemany("INSERT INTO srs_flow VALUES (?,?,?)", rows)
        raw.commit()
        raw.close()
        self.ok, self.state = ok, state

    def can_hand_off(self, case):
        return self.ok

    def status(self, case):
        return {"state": self.state}


class Handoff:
    def __init__(self, flow, result=None, error=None, plan_error=None):
        self.flow, self.requested, self.welcomed, self.ran = flow, [], [], []
        self.result = result or {"finished": True, "failed": {}}
        self.error, self.plan_error = error, plan_error

    def build_plan(self, case):
        if self.plan_error:
            raise self.plan_error
        return "PLAN"

    def request_approval(self, plan):
        self.requested.append(plan)
        return 3, None

    async def run(self, client, agent, key, plan, token):
        self.ran.append((agent, key, plan, token))
        if self.error:
            raise self.error
        return self.result

    def welcome_draft(self, case):
        self.welcomed.append(case)
        return 4, None


class Client:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


AGENTS = SimpleNamespace(issue=lambda agent, case: "KEY")


def run(handoff, body=BODY):
    return asyncio.run(h.run_handoff(handoff, Client, AGENTS, "C1", body))


def test_a_ready_case_is_requested_once_per_version(tmp_path):
    handoff = Handoff(Flow(tmp_path, [("C1", "ready", 1), ("C2", "qa", 1)]))
    assert h.request_handoffs(handoff) == [("C1", "handoff approval requested as 3")]
    assert h.request_handoffs(handoff) == [] and handoff.requested == ["PLAN"]


def test_stopped_or_not_signed_cases_are_not_requested(tmp_path):
    ready = [("C1", "ready", 1)]
    assert h.request_handoffs(Handoff(Flow(tmp_path, ready)), stopped=lambda c: True) == []
    other = tmp_path / "o"
    other.mkdir()
    assert h.request_handoffs(Handoff(Flow(other, ready, ok=False))) == []


def test_a_refusal_is_not_marked_so_it_is_tried_again(tmp_path):
    handoff = Handoff(Flow(tmp_path, [("C1", "ready", 1)]), plan_error=Denied("no sign-off"))
    assert h.request_handoffs(handoff)[0][1].startswith("skipped")
    handoff.plan_error = None
    assert h.request_handoffs(handoff)[0][1].startswith("handoff approval requested")


def test_the_approved_token_runs_the_handoff_and_drafts_the_welcome(tmp_path):
    handoff = Handoff(Flow(tmp_path, []))
    assert run(handoff) == "finished"
    assert handoff.ran == [("handoff", "KEY", "PLAN", "tok")] and handoff.welcomed == ["C1"]


def test_an_unfinished_handoff_needs_a_human_and_no_welcome(tmp_path):
    handoff = Handoff(Flow(tmp_path, []), result={"finished": False, "failed": {"repo": "x"}})
    assert run(handoff).startswith("needs human") and handoff.welcomed == []


def test_a_refused_token_needs_a_human(tmp_path):
    handoff = Handoff(Flow(tmp_path, []), error=Denied("token already used or void"))
    assert run(handoff).startswith("needs human") and handoff.welcomed == []


def test_other_states_and_rejections_do_nothing(tmp_path):
    handoff = Handoff(Flow(tmp_path, [], state="handed_off"))
    assert run(handoff).startswith("skipped") and handoff.ran == []
    assert run(Handoff(Flow(tmp_path, [])), {**BODY, "decision": "rejected"}).startswith("ignored")


def test_a_wrapped_real_error_is_raised_so_the_message_is_retried(tmp_path):
    group = BaseExceptionGroup("tool session", [RuntimeError("boom")])
    with pytest.raises(RuntimeError):
        run(Handoff(Flow(tmp_path, []), error=group))


def test_the_message_handler_calls_the_handoff():
    seen = []

    async def job(case, body):
        seen.append((case, body["approval_token"]))
        return "finished"

    class Audit:
        def append(self, *args, **kwargs):
            pass

    handler = work.make_handler("key", "http://front", SimpleNamespace(audit=Audit()),
                                flow=object(), inbox_db="x", handoff=job)
    asyncio.run(handler({"type": "approval_result", "case_id": "C1", "body": BODY}))
    assert seen == [("C1", "tok")]