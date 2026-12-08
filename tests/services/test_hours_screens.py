"""Free tests: the hours screens call AfterDeal and nothing else; the budget comes from the SRS."""

from types import SimpleNamespace

import pytest

from services.dashboard import hours_screens as h
from services.dashboard import pages
from services.dashboard.app import build_app
from shared.auth import Denied


class Deal:
    db_path = None

    def __init__(self, alerts=()):
        self.alerts, self.calls = list(alerts), []

    def record_progress(self, token, case, used, done, unpriced):
        self.calls.append(("progress", case, used, done, unpriced))

    def check_overrun(self, case, budget):
        self.calls.append(("check", case, budget))
        return self.alerts

    def record_actual(self, token, case, req, estimated, real, outcome):
        self.calls.append(("actual", case, req, estimated, real, outcome))

    def decide_overrun(self, token, case, choice, why):
        if token == "bad":
            raise Denied("only the Owner decides")
        self.calls.append(("decide", case, choice, why))


def gap(req, hours):
    return SimpleNamespace(req=req, hours=(hours, hours, hours))


@pytest.fixture(autouse=True)
def stand_in_srs(monkeypatch):
    srs = SimpleNamespace(gaps=[gap("R1", 10.0), gap("R2", 5.0)])
    monkeypatch.setattr(h, "load_srs", lambda deal, case: srs)
    return srs


def test_the_budget_is_the_estimate_of_all_the_work_in_the_srs():
    assert h.budget_hours(Deal(), "C-1") == 15.0


def test_saving_progress_records_it_and_checks_the_overrun_against_the_budget():
    deal = Deal()
    message = h.save_progress(deal, "t", "C-1", {"hours_used": "3", "done_percent": "20"})
    assert deal.calls == [("progress", "C-1", 3.0, 20.0, 0.0), ("check", "C-1", 15.0)]
    assert message == "Saved. No alert."


def test_an_alert_is_shown_to_the_person_who_entered_the_hours():
    alert = SimpleNamespace(level="red", detail="85% of the budget is used")
    message = h.save_progress(Deal([alert]), "t", "C-1",
                              {"hours_used": "13", "done_percent": "50", "unpriced_hours": "1"})
    assert "red: 85% of the budget is used" in message


def test_a_case_without_estimated_hours_cannot_take_progress(stand_in_srs):
    stand_in_srs.gaps = []
    deal = Deal()
    with pytest.raises(ValueError):
        h.save_progress(deal, "t", "C-1", {"hours_used": "1", "done_percent": "1"})
    assert deal.calls == []


def test_real_hours_use_the_estimate_from_the_srs_and_need_a_known_requirement():
    deal = Deal()
    h.save_actual(deal, "t", "C-1", {"req": "R2", "real": "6", "outcome": "done"})
    assert deal.calls == [("actual", "C-1", "R2", 5.0, 6.0, "done")]
    with pytest.raises(ValueError):
        h.save_actual(deal, "t", "C-1", {"req": "R9", "real": "6", "outcome": "done"})


def test_the_owner_decision_goes_through_and_a_refusal_is_not_hidden():
    deal = Deal()
    assert h.save_decision(deal, "t", "C-1", {"choice": "absorb", "why": "goodwill"}) == "Decision saved."
    assert deal.calls == [("decide", "C-1", "absorb", "goodwill")]
    with pytest.raises(Denied):
        h.save_decision(deal, "bad", "C-1", {"choice": "absorb", "why": "x"})


def paths(ctx):
    return {r.path for r in build_app(ctx).routes}


def test_hours_routes_exist_only_with_the_after_deal_tools():
    found = paths(SimpleNamespace(auth=None, panel=None, after_deal=Deal()))
    assert {"/hours", "/hours/{case}", "/hours/{case}/progress", "/hours/{case}/actual",
            "/hours/{case}/decide"} <= found
    assert not any(p.startswith("/hours") for p in paths(SimpleNamespace(auth=None, panel=None)))


def test_the_menu_has_a_link_to_the_hours_page():
    assert '<a href="/hours">Hours</a>' in pages.NAV