"""Free tests for the Front Desk loop. The AI parts are stand-ins."""

import asyncio

from services.front_desk.loop import FrontDesk
from shared.a2a.messages import check_body
from shared.database import connect
from tests.services.test_approvals import world  # noqa: F401  (pytest fixture)
from tests.services.test_intake import make


class Cases:
    rules = {"labels": {"business": "Business", "goal": "Main goal"}}

    def __init__(self):
        self.status = {}

    def state(self, case):
        return {"status": self.status.get(case, "asking")}

    def facts(self, case):
        return {"business": {"status": "known", "value": "Fake Bakery"},
                "goal": {"status": "assumed", "value": "take orders online"}}


class Coordinator:
    def __init__(self, queue, fail=False):
        self.queue, self.cases, self.handled, self.fail = queue, Cases(), [], fail

    def queue_consent(self, case):
        return self.queue.add("approve_outgoing", case, "consent_notice",
                              f"Subject: Hello [{case}]\nPlease reply I agree.\n", {"system"})

    def confirm_summary(self, case, words):
        return "that is right" in words

    def handle(self, case):
        if self.fail:
            raise RuntimeError("no AI answer")
        self.handled.append(case)


def desk(world, coordinator=None, send_brief=None):
    coordinator = coordinator or Coordinator(world.queue)
    return FrontDesk(world.intake, coordinator, world.client, world.queue,
                     world.path / "mail" / "inbox", world.path / "mail" / "outbox", send_brief)


def drop(d, name, raw):
    (d.inbox / f"{name}.eml").write_bytes(raw)


def test_new_client_gets_consent_notice_queued(world):
    d = desk(world)
    drop(d, "a", make("I want an app", message_id="<new@fake.test>"))
    assert d.work() == [("C-2", "consent queued")]
    assert [w["item"] for w in world.queue.waiting()] == ["consent_notice"]


def test_client_answer_runs_discovery(world):
    d = desk(world)
    drop(d, "a", make("We sell cakes", message_id="<m2@fake.test>", headers=world.thread))
    assert ("C-1", "discovery: done") in d.work()
    assert d.coordinator.handled == ["C-1"]


def test_failed_discovery_is_retried(world):
    d = desk(world, Coordinator(world.queue, fail=True))
    drop(d, "a", make("We sell cakes", message_id="<m3@fake.test>", headers=world.thread))
    assert ("C-1", "error: RuntimeError") in d.work()
    d.coordinator.fail = False
    assert ("C-1", "discovery: done") in d.work()
    assert d.retry == set()


def test_confirmed_case_is_briefed_once(world):
    sent = []

    async def send(case, body):
        check_body("new_case_brief", body)  # the brief must pass the A2A rules
        sent.append(case)
        return "accepted"

    d = desk(world, send_brief=send)
    with connect(world.intake.db_path) as db:
        db.execute("INSERT INTO discovery VALUES ('C-1', 2, 0, 'confirmed', 0, 'x')")
    asyncio.run(d.tick())
    asyncio.run(d.tick())
    assert sent == ["C-1"]


def test_brief_not_accepted_is_tried_again(world):
    answers = ["rejected", "accepted"]

    async def send(case, body):
        return answers.pop(0)

    d = desk(world, send_brief=send)
    with connect(world.intake.db_path) as db:
        db.execute("INSERT INTO discovery VALUES ('C-1', 2, 0, 'confirmed', 0, 'x')")
    asyncio.run(d.tick())
    assert d.pending_briefs() == ["C-1"]
    asyncio.run(d.tick())
    assert d.pending_briefs() == []