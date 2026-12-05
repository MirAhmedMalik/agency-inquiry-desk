"""Free tests: the SRS screen actions call the flow and nothing else."""

import pytest

from services.dashboard import srs_screens as s
from shared.auth import Denied


class Flow:
    def __init__(self, state="internal_approval"):
        self.state, self.calls = state, []

    def cse_review(self, token, case, ok, note=""):
        self.calls.append(("cse", ok, note))
        return self.state

    def request_internal(self, case, text):
        self.calls.append(("request", text))
        return 5, None

    def qa_signoff(self, token, case):
        raise Denied("not your role")

    def ops_signoff(self, token, case):
        return "ready"

    def owner_decide(self, token, case, resume, note):
        self.calls.append(("owner", resume, note))
        return "drafting" if resume else "stopped"


@pytest.fixture(autouse=True)
def stand_ins(monkeypatch):
    monkeypatch.setattr(s, "load_srs", lambda flow, case: "SRS")
    monkeypatch.setattr(s, "render_technical", lambda srs: "TECH")


def test_cse_ok_sends_the_technical_text_to_the_approver():
    flow = Flow()
    assert "request 5" in s.ACTIONS["cse_ok"](flow, "t", "C1", {})
    assert flow.calls == [("cse", True, ""), ("request", "TECH")]


def test_cse_ok_in_another_state_asks_for_no_approval():
    flow = Flow(state="drafting")
    assert s.ACTIONS["cse_ok"](flow, "t", "C1", {}).startswith("Moved")
    assert flow.calls == [("cse", True, "")]


def test_sending_back_needs_a_note():
    with pytest.raises(ValueError):
        s.ACTIONS["cse_no"](Flow(), "t", "C1", {"note": " "})


def test_owner_choice_and_reason():
    flow = Flow()
    assert "drafting" in s.ACTIONS["owner"](flow, "t", "C1", {"choice": "resume", "note": "ok"})
    assert "stopped" in s.ACTIONS["owner"](flow, "t", "C1", {"choice": "stop", "note": "no"})
    with pytest.raises(ValueError):
        s.ACTIONS["owner"](flow, "t", "C1", {"choice": "stop"})


def test_a_refusal_from_the_flow_is_not_hidden():
    with pytest.raises(Denied):
        s.ACTIONS["qa"](Flow(), "t", "C1", {})
    assert "ready" in s.ACTIONS["ops"](Flow(), "t", "C1", {})