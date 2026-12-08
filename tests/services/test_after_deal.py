"""Free tests: reminders on the fake clock, scope decisions, change gating, overrun alerts."""

from types import SimpleNamespace

import pytest

from services.back_office.after_deal import AfterDeal
from services.front_desk.agents import scope_watcher
from services.front_desk.agents.scope_watcher import ScopeDesk, Suggestion
from services.front_desk.followup import FollowUp
from services.front_desk.client_approval import ClientApprovals
from shared.auth import Denied
from shared.catalog import Catalog
from shared.control import Control
from shared.database import connect
from tests.services.test_approvals import OFFER, world  # noqa: F401
from tests.services.test_discovery import FakeLLM
from tests.services.test_intake import make
from tests.services.test_money import QUOTE

CATALOG = Catalog()


@pytest.fixture
def desk(world):  # noqa: F811
    follow = FollowUp(world.intake, world.path / "outbox")
    deal = AfterDeal(world.queue.db_path, world.auth, CATALOG,
                     ClientApprovals(world.queue, world.intake, world.path / "outbox"))
    scope = ScopeDesk(world.queue.db_path, world.auth)
    return SimpleNamespace(world=world, follow=follow, deal=deal, scope=scope)


def sent(world):
    return sorted(p.name for p in (world.path / "outbox").glob("*.eml"))


def test_silent_client_gets_day_3_and_day_7_reminders_then_on_hold(desk):
    w = desk.world
    w.send_offer()
    assert desk.follow.run() == []                      # same day: nothing
    w.clock.advance(days=3)                             # a Thursday, in working hours
    assert desk.follow.run() == [("C-1", "reminder_day3")]
    assert desk.follow.run() == []                      # once only
    w.clock.advance(days=4)
    assert desk.follow.run() == [("C-1", "reminder_day7")]
    w.clock.advance(days=7)
    assert desk.follow.run() == [("C-1", "on_hold")]
    assert desk.follow.run() == []                      # on hold: no more mail
    names = sent(w)
    assert any("reminder_day3" in n for n in names) and any("reminder_day7" in n for n in names)
    assert not any("reminder" in n and "day14" in n for n in names)


def test_a_reply_stops_the_reminders(desk):
    w = desk.world
    w.send_offer()
    w.clock.advance(days=2)
    w.intake.process(make("What does it cost?", headers=w.thread))
    w.clock.advance(days=3)
    assert desk.follow.run() == []


def test_no_reminder_before_a_human_approved_a_first_message(desk):
    w = desk.world
    with connect(w.queue.db_path) as db:
        db.execute("INSERT INTO sent_mail (case_id, kind, at, anchor) VALUES ('C-1', 'x', ?, NULL)",
                   (w.clock.now().isoformat(),))
    w.clock.advance(days=3)
    assert desk.follow.run() == []                      # nothing approved yet


def test_no_reminders_outside_working_hours_or_when_stopped(desk):
    w = desk.world
    w.send_offer()
    w.clock.advance(days=5, hours=12)                   # a Saturday evening
    assert desk.follow.run() == []
    w.clock.advance(days=2)                             # Monday again
    Control(w.queue.db_path).stop_case("C-1", "test")
    assert desk.follow.run() == []


def test_reminder_text_is_fixed_and_has_no_price_or_link(desk):
    from services.front_desk import outbound
    for name in ("reminder_day3", "reminder_day7"):
        text = outbound.render(name, "C-1")
        assert "[C-1]" in text and "AI assistant" in text and "http" not in text


AGREED = [{"req": "R3", "text": "Give reward points"}]


def ai(**answer):
    return FakeLLM({"suggestion": "change_order", "req": "", "reason": "new work", **answer})


def test_scope_watcher_only_suggests_and_unsure_is_the_fallback():
    assert scope_watcher.suggest(ai(), "C-1", AGREED, "bookings").suggestion == "change_order"
    inc = ai(suggestion="included", req="R3")
    assert scope_watcher.suggest(inc, "C-1", AGREED, "points").req == "R3"
    for bad in (ai(suggestion="included", req="R9"), ai(suggestion="free_stuff"),
                ai(suggestion="included", req="")):
        assert scope_watcher.suggest(bad, "C-1", AGREED, "x").suggestion == "unsure"


def test_a_human_decides_and_goodwill_needs_a_reason(desk):
    w = desk.world
    number = desk.scope.add("C-1", "a small change", Suggestion("goodwill", "", "tiny"))
    assert [row[0] for row in desk.scope.waiting()] == [number]
    with pytest.raises(Denied):
        desk.scope.decide(w.login("cse"), number, "goodwill", "ok")        # wrong role
    with pytest.raises(Denied, match="reason"):
        desk.scope.decide(w.login("approver"), number, "goodwill", "")
    with pytest.raises(Denied, match="choose"):
        desk.scope.decide(w.login("approver"), number, "unsure", "x")
    assert desk.scope.decide(w.login("approver"), number, "goodwill", "kept the client happy")
    assert desk.scope.waiting() == []
    with pytest.raises(Denied):
        desk.scope.decide(w.login("approver"), number, "declined", "again")
    assert any(r["action"] == "scope.decide" for r in w.audit.read(viewer="t"))


def test_no_work_on_a_change_before_the_client_approves_it(desk):
    w = desk.world
    number = desk.deal.open_change("C-1", "also table booking")
    desk.deal.price_change("C-1", number, list(QUOTE.items))
    assert not desk.deal.work_allowed("C-1", number)
    # the offer for the change goes out like any offer, with a client code
    price_n, price = w.queue.add("approve_price", "C-1", f"change-{number}-price", "q",
                                 {"estimator"})
    n, target = w.queue.add("approve_outgoing", "C-1", f"change-{number}", "Subject: Change"
                            " [C-1]\nHello\n", {"proposal_writer"})
    w.client.send_offer(w.approve(price_n), price, w.approve(n), target,
                        "Subject: Change [C-1]\nHello\n", ())
    assert not desk.deal.work_allowed("C-1", number)    # sent, but not yet approved
    assert w.says(w.code()) == "approved"
    assert desk.deal.work_allowed("C-1", number)


def test_real_hours_are_entered_by_people_and_a_steady_bias_is_noticed(desk):
    w = desk.world
    deal = desk.deal
    with pytest.raises(Denied):
        deal.record_actual(w.login("viewer"), "C-1", "R1", 10, 12, "done")
    with pytest.raises(Denied):
        deal.record_actual(w.login("cse"), "C-1", "R1", 0, 12, "done")
    for n in range(4):
        deal.record_actual(w.login("cse"), "C-1", f"R{n}", 10, 13, "delivered")
    assert deal.accuracy()["notice"] == ""              # too few projects to say
    deal.record_actual(w.login("cse"), "C-1", "R9", 10, 14, "delivered")
    result = deal.accuracy()
    assert result["projects"] == 5 and result["average_error_percent"] > 15
    assert "too low" in result["notice"] and "second person" in result["notice"]


def test_mixed_errors_give_no_notice(desk):
    w = desk.world
    for n, real in enumerate((8, 13, 9, 14, 10)):
        desk.deal.record_actual(w.login("owner_a"), "C-1", f"R{n}", 10, real, "done")
    assert desk.deal.accuracy()["notice"] == ""


@pytest.mark.parametrize("used,done,unpriced,expected", [
    (50, 50, 0, []),
    (76, 76, 0, [("used", "amber")]),
    (91, 91, 0, [("used", "red")]),
    (101, 100, 0, [("used", "stop")]),
    (50, 38, 0, [("burn_gap", "amber")]),
    (50, 28, 0, [("burn_gap", "red")]),
    (40, 40, 4, [("unpriced", "amber")]),
    (40, 40, 6, [("unpriced", "red")]),
])
def test_overrun_alerts_fire_at_the_set_levels(desk, used, done, unpriced, expected):
    w = desk.world
    desk.deal.record_progress(w.login("cse"), "C-1", used, done, unpriced)
    alerts = desk.deal.check_overrun("C-1", 100)
    assert [(a.kind, a.level) for a in alerts] == expected


def test_at_100_percent_work_stops_until_the_owner_decides(desk):
    w = desk.world
    desk.deal.record_progress(w.login("cse"), "C-1", 100, 90)
    desk.deal.check_overrun("C-1", 100)
    assert desk.deal.work_blocked("C-1")
    with pytest.raises(Denied):
        desk.deal.decide_overrun(w.login("cse"), "C-1", "absorb", "ok")
    with pytest.raises(Denied):
        desk.deal.decide_overrun(w.login("owner_a"), "C-1", "absorb", "")
    with pytest.raises(Denied):
        desk.deal.decide_overrun(w.login("owner_a"), "C-1", "ignore", "x")
    desk.deal.decide_overrun(w.login("owner_a"), "C-1", "change_request", "client wants more")
    assert not desk.deal.work_blocked("C-1")
    assert any(r["action"] == "overrun.decide" for r in w.audit.read(viewer="t"))


def set_mode(world, mode):
    with connect(world.queue.db_path) as db:
        db.execute("INSERT OR REPLACE INTO controls VALUES ('mode', ?)", (mode,))


def test_safe_mode_stops_reminders_until_a_person_turns_it_off(desk):
    w = desk.world
    w.send_offer()
    w.clock.advance(days=3)
    set_mode(w, "safe")
    assert desk.follow.run() == []                      # nothing leaves without a person
    assert not any("reminder" in n for n in sent(w))
    set_mode(w, "normal")
    assert desk.follow.run() == [("C-1", "reminder_day3")]   # sent once, not twice
    assert len([n for n in sent(w) if "reminder_day3" in n]) == 1


def test_maintenance_mode_keeps_new_mail_safe_in_the_inbox(world):  # noqa: F811
    inbox = world.path / "mail" / "inbox"
    inbox.mkdir(parents=True)
    (inbox / "1.eml").write_bytes(make())
    set_mode(world, "maintenance")
    assert world.intake.process_folder(inbox) == []
    assert len(list(inbox.glob("*.eml"))) == 1          # still there, nothing lost
    set_mode(world, "normal")
    assert [o.status for o in world.intake.process_folder(inbox)] == ["needs_consent"]


def test_the_learning_step_saves_only_what_an_allowed_person_enters(desk):
    w = desk.world
    before = Catalog().past_projects

    def saved():
        with connect(w.queue.db_path) as db:
            return [row[0] for row in db.execute("SELECT by FROM actuals")]

    for session in ("not-a-session", w.login("viewer")):
        with pytest.raises(Denied):
            desk.deal.record_actual(session, "C-1", "R1", 10, 12, "done")
    assert saved() == []
    desk.deal.record_actual(w.login("cse"), "C-1", "R1", 10, 12, "done")
    assert len(saved()) == 1 and saved()[0].startswith("staff:")
    assert Catalog().past_projects == before