"""Free tests: the receiver answers at once, slow work runs in the background."""

import asyncio
import sqlite3
import time
from datetime import datetime, timezone
from types import SimpleNamespace

from services.back_office.retry import retry_new
from shared.a2a import transport


class Audit:
    def __init__(self):
        self.rows = []

    def append(self, *args, **kwargs):
        self.rows.append((args, kwargs))


class FakeInbox:
    me = "back_office"

    def __init__(self, content):
        self.content, self.audit, self.finished = content, Audit(), []

    def receive(self, wire):
        return "accepted", self.content

    def done(self, message_id):
        self.finished.append(message_id)


class Control:
    def stopped(self, case):
        return False


class Queue:
    def __init__(self):
        self.events = []

    async def enqueue_event(self, event):
        self.events.append(event)


def content():
    return {"id": "m1", "case_id": "C-1", "type": "new_case_brief", "sender": "front_desk",
            "body": {}, "version": 1}


def run_execute(monkeypatch, handler):
    monkeypatch.setattr(transport, "get_data_parts", lambda parts: [{"wire": 1}])
    inbox, queue = FakeInbox(content()), Queue()
    receiver = transport.Receiver(inbox, handler, Control())
    context = SimpleNamespace(message=SimpleNamespace(parts=[object()]))

    async def go():
        started = time.monotonic()
        await receiver.execute(context, queue)
        replied_after = time.monotonic() - started
        finished_at_reply = list(inbox.finished)
        await asyncio.sleep(0.8)
        return replied_after, finished_at_reply

    replied_after, finished_at_reply = asyncio.run(go())
    return inbox, queue, replied_after, finished_at_reply


def test_slow_handler_does_not_delay_the_reply(monkeypatch):
    async def slow(_content):
        await asyncio.sleep(0.5)

    inbox, queue, replied_after, finished_at_reply = run_execute(monkeypatch, slow)
    assert replied_after < 0.3
    assert finished_at_reply == []          # not done yet when the reply went out
    assert inbox.finished == ["m1"]         # done afterwards
    assert len(queue.events) == 1
    assert "m1" not in transport.IN_FLIGHT


def test_failing_handler_leaves_the_message_new(monkeypatch):
    async def broken(_content):
        raise RuntimeError("provider down")

    inbox, queue, _, _ = run_execute(monkeypatch, broken)
    assert inbox.finished == []
    assert any(args[1:3] == ("a2a.handle", "failed") for args, _ in inbox.audit.rows)
    assert len(queue.events) == 1
    assert "m1" not in transport.IN_FLIGHT


def test_retry_skips_a_message_that_is_being_worked_on(tmp_path):
    path = tmp_path / "b.db"
    raw = sqlite3.connect(path)
    raw.execute("CREATE TABLE inbox (id TEXT PRIMARY KEY, at TEXT, case_id TEXT, type TEXT,"
                " sender TEXT, body TEXT, status TEXT DEFAULT 'new')")
    for message_id in ("busy", "idle"):
        raw.execute("INSERT INTO inbox (id, at, case_id, type, sender, body) VALUES (?,?,?,?,?,?)",
                    (message_id, "2026-12-06T00:00:00+00:00", "C-1", "new_case_brief",
                     "front_desk", "{}"))
    raw.commit()
    raw.close()
    seen = []

    async def handler(item):
        seen.append(item["id"])

    transport.IN_FLIGHT.add("busy")
    try:
        asyncio.run(retry_new(path, handler, Control(), Audit(), min_age=0,
                              now=datetime(2026, 12, 6, 1, tzinfo=timezone.utc)))
    finally:
        transport.IN_FLIGHT.discard("busy")
    assert seen == ["idle"]