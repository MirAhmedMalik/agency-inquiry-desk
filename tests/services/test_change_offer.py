"""Free tests: a change quote becomes two approvals; the offer goes out only when both are
ready, once. Change items never go through the plain-text sender. The AI parts are stand-ins."""

import asyncio
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from services.back_office.retry import retry_new
from services.front_desk import change_offer as co
from services.front_desk.actions import act_on_ready
from shared import pricing
from shared.a2a.inbox import SCHEMA
from shared.approval_queue import bundle
from shared.auth import Denied
from shared.auth.approvals import Target

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
QUOTE = SimpleNamespace(items=[SimpleNamespace(text="Table booking")],
                        options={"basic": SimpleNamespace(price=1000, high=1200)})
WORDS = SimpleNamespace(intro="Hello", needs={"R1": "Tables can be booked."})
BODY = {"change": 3, "solution": "none", "items": ["x"], "flags": ["none"],
        "reviews": ["review|check the hours"]}


class Audit:
    def __init__(self):
        self.rows = []

    def append(self, *args, **kwargs):
        self.rows.append(args)


class Queue:
    def __init__(self, ready=()):
        self.added, self._ready, self.cleared = [], list(ready), []
        self.audit, self.approvals = Audit(), object()
        self.clock = SimpleNamespace(now=lambda: 0)

    def add(self, *args):
        self.added.append(args)
        return len(self.added), None

    def ready(self):
        return list(self._ready)

    def content(self, number):
        return "x"

    def clear(self, number):
        self.cleared.append(number)


def write_pdf(sections, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"pdf")
    return path


@pytest.fixture
def world(tmp_path, monkeypatch):
    queue = Queue()
    desk = SimpleNamespace(
        intake=SimpleNamespace(db_path=tmp_path / "m.db"),
        coordinator=SimpleNamespace(
            cases=SimpleNamespace(facts=lambda c: {"business": {"value": "A cafe"}}),
            strong_llm=None, small_llm=None),
        queue=queue, audit=Audit(), brief=lambda case: {"needs": ["Your business: A cafe"]})
    monkeypatch.setattr(co, "decode_items", lambda lines: ["item"])
    monkeypatch.setattr(co.pricing, "build_quote", lambda cat, items: QUOTE)
    monkeypatch.setattr(co.pricing, "verify", lambda cat, quote: None)
    monkeypatch.setattr(co.proposal_pdf, "quote_hash",
                        lambda quote: "abcdef123456")  # pragma: allowlist secret
    monkeypatch.setattr(co.proposal_pdf, "content", lambda *a: [("", ["x"])])
    monkeypatch.setattr(co.proposal_pdf, "build", write_pdf)
    monkeypatch.setattr(co.proposal_writer, "write", lambda *a: (WORDS, ""))
    monkeypatch.setattr(co.output_reviewer, "review",
                        lambda *a: SimpleNamespace(passed=True, problems=()))
    catalog = SimpleNamespace(price=lambda key: "PKR")
    return SimpleNamespace(change=co.ChangeDesk(desk, catalog, tmp_path), queue=queue)


def test_a_change_quote_queues_the_price_and_the_offer_once(world):
    assert world.change.build("C-1", BODY) == "queued: price and change offer"
    assert world.change.build("C-1", BODY) == "already queued"
    price, offer = world.queue.added
    assert price[:3] == ("approve_price", "C-1", "change-3-price") and price[4] == {"system"}
    assert price[5] == ("review|check the hours",)
    assert offer[:3] == ("approve_outgoing", "C-1", "change-3") and offer[4] == {"proposal_writer"}
    saved = world.change.store.get("C-1", 3)
    assert (saved["number"], saved["price_number"]) == (2, 1)
    assert offer[3] == bundle(saved["text"], saved["attachments"])  # what send_offer will check


def test_a_bad_quote_or_a_failed_review_queues_nothing(world, monkeypatch):
    def bad(cat, items):
        raise pricing.BadPrice("nothing we can offer as a must-have")

    monkeypatch.setattr(co.pricing, "build_quote", bad)
    assert world.change.build("C-1", BODY).startswith("needs human: quote")
    monkeypatch.undo()
    assert world.queue.added == []


def test_a_failed_review_needs_a_human(world, monkeypatch):
    monkeypatch.setattr(co.output_reviewer, "review",
                        lambda *a: SimpleNamespace(passed=False, problems=("a price",)))
    assert world.change.build("C-1", BODY).startswith("needs human: reviewer")
    assert world.queue.added == []


class Client:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def send_offer(self, price_token, price_target, message_token, target, text, attachments):
        if self.fail:
            raise Denied("not the approved offer")
        self.calls.append((price_token, message_token, text))


PRICE = Target("approve_price", "C1", "change-3-price", 1, "p")
OFFER = Target("approve_outgoing", "C1", "change-3", 1, "o")
PLAIN = Target("approve_outgoing", "C1", "offer", 1, "x")


def store(tmp_path, number=2, price_number=1):
    s = co.ChangeStore(tmp_path / "c.db")
    s.put("C1", 3, number=number, price_number=price_number, quote_hash="h",
          text="Subject: x [C1]\nhi\n", attachments=())
    return s


def test_sends_once_when_both_are_ready(tmp_path):
    queue, client = Queue([(1, PRICE, "tp"), (2, OFFER, "tm"), (3, PLAIN, "other")]), Client()
    assert co.act_on_changes(client, queue, store(tmp_path)) == [(2, "change offer sent")]
    assert client.calls == [("tp", "tm", "Subject: x [C1]\nhi\n")]
    assert sorted(queue.cleared) == [1, 2]


def test_waits_for_the_price(tmp_path):
    queue, client = Queue([(2, OFFER, "tm")]), Client()
    assert co.act_on_changes(client, queue, store(tmp_path)) == []
    assert client.calls == [] and queue.cleared == []


def test_stale_offer_and_old_price_are_never_used(tmp_path):
    queue, client = Queue([(1, PRICE, "tp"), (9, OFFER, "tm")]), Client()
    assert co.act_on_changes(client, queue, store(tmp_path)) == [(9, "stale change offer dropped")]
    assert client.calls == [] and queue.cleared == [9]
    other = tmp_path / "o"
    other.mkdir()
    queue2 = Queue([(5, PRICE, "tp"), (2, OFFER, "tm")])
    assert co.act_on_changes(client, queue2, store(other)) == [] and queue2.cleared == [5]


def test_a_refusal_is_audited_and_the_tokens_are_forgotten(tmp_path):
    queue = Queue([(1, PRICE, "tp"), (2, OFFER, "tm")])
    result = co.act_on_changes(Client(fail=True), queue, store(tmp_path))
    assert result == [(2, "refused: not the approved offer")]
    assert sorted(queue.cleared) == [1, 2] and queue.audit.rows


def test_the_plain_sender_leaves_change_items_alone(tmp_path):
    queue = Queue([(2, OFFER, "tm")])
    assert act_on_ready(queue, SimpleNamespace(), tmp_path) == []
    assert queue.cleared == []  # the token is not used up


def test_the_front_desk_inbox_retries_only_the_types_it_is_given(tmp_path):
    path = tmp_path / "front_desk.db"
    raw = sqlite3.connect(path)
    raw.executescript(SCHEMA)
    for i, kind in enumerate(("change_quote", "srs_ready")):
        raw.execute("INSERT INTO inbox (id, at, case_id, type, sender, body) VALUES (?,?,?,?,?,?)",
                    (f"m{i}", (NOW - timedelta(seconds=300)).isoformat(), "C-1", kind,
                     "back_office", json.dumps({"x": 1})))
    raw.commit()
    raw.close()
    seen = []

    async def handler(content):
        seen.append(content["type"])

    control = SimpleNamespace(stopped=lambda case: False)
    result = asyncio.run(retry_new(path, handler, control, Audit(), now=NOW,
                                   types={"change_quote"}))
    assert result == [("C-1", "retried")] and seen == ["change_quote"]