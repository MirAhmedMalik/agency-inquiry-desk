"""Free tests: the hours pages drawn for real logins with a real AfterDeal (SRS and case list stood in)."""

from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

from services.back_office.after_deal import AfterDeal
from services.dashboard import hours_screens as h
from services.dashboard.app import build_app, csrf_for
from shared.catalog import Catalog
from tests.services.test_dashboard import web  # noqa: F401


@pytest.fixture
def hours(web, monkeypatch):  # noqa: F811
    srs = SimpleNamespace(gaps=[SimpleNamespace(req="R1", hours=(10.0, 10.0, 10.0)),
                                SimpleNamespace(req="R2", hours=(5.0, 5.0, 5.0))])
    monkeypatch.setattr(h, "load_srs", lambda deal, case: srs)
    monkeypatch.setattr(h, "cases", lambda deal: [("C-1", "drafting", 1)])
    web.ctx.after_deal = AfterDeal(web.db, web.ctx.auth, Catalog())
    app = build_app(web.ctx)

    def as_user(name):
        client = TestClient(app, base_url="http://127.0.0.1:8703", follow_redirects=False)
        token = web.login(name)
        client.cookies.set("session", token)

        def post(path, **data):
            return client.post(path, data={"csrf": csrf_for(token), **data})
        return SimpleNamespace(get=client.get, post=post)

    return SimpleNamespace(as_user=as_user, deal=web.ctx.after_deal, anonymous=TestClient(
        app, base_url="http://127.0.0.1:8703", follow_redirects=False))


def test_logged_out_sees_no_hours(hours):
    assert "C-1" not in hours.anonymous.get("/hours").text


def test_the_list_and_the_case_page_show_the_budget(hours):
    owner = hours.as_user("owner")
    assert "15.0 h" in owner.get("/hours").text
    page = owner.get("/hours/C-1").text
    assert "Budget: 15.0 hours" in page and "Enter progress" in page and "R2" in page


def test_overrun_stops_the_work_until_the_owner_decides(hours):
    owner = hours.as_user("owner")
    sent = owner.post("/hours/C-1/progress", hours_used="15", done_percent="10")
    assert sent.status_code < 400 and "stop" in sent.text
    assert hours.deal.work_blocked("C-1")
    assert "Work is stopped" in owner.get("/hours/C-1").text
    decided = owner.post("/hours/C-1/decide", choice="absorb", why="goodwill to the client")
    assert decided.status_code < 400 and "Decision saved" in decided.text
    assert not hours.deal.work_blocked("C-1")
    assert "goodwill to the client" in owner.get("/hours/C-1").text


def test_real_hours_are_saved_from_the_page(hours):
    owner = hours.as_user("owner")
    sent = owner.post("/hours/C-1/actual", req="R2", real="6", outcome="done")
    assert sent.status_code < 400 and "Saved the real hours for R2" in sent.text
    assert hours.deal.accuracy()["projects"] == 1


def test_a_cse_can_enter_hours_but_cannot_decide(hours):
    cse = hours.as_user("cse")
    cse.post("/hours/C-1/progress", hours_used="15", done_percent="10")
    page = cse.get("/hours/C-1").text
    assert "the Owner must decide" in page and "Save the decision" not in page
    refused = cse.post("/hours/C-1/decide", choice="absorb", why="x")
    assert refused.status_code == 403 and hours.deal.work_blocked("C-1")


def test_a_wrong_number_is_refused_with_a_message(hours):
    owner = hours.as_user("owner")
    refused = owner.post("/hours/C-1/progress", hours_used="5", done_percent="150")
    assert refused.status_code in (400, 403) and "Not done" in refused.text