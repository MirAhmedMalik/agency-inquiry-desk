"""Free tests: approved Back Office items are sent once as a checked approval_result."""

import asyncio

from services.front_desk.back_items import send_back_items
from shared.a2a.messages import check_body
from shared.auth.approvals import Target


class Audit:
    def __init__(self):
        self.rows = []

    def append(self, *args, **kwargs):
        self.rows.append(args)


class Queue:
    def __init__(self, ready):
        self._ready, self.cleared, self.audit = ready, [], Audit()

    def ready(self):
        return list(self._ready)

    def clear(self, number):
        self.cleared.append(number)


SRS = Target("approve_srs", "C1", "srs", 2, "h")
TEXT = Target("approve_outgoing", "C1", "offer", 1, "h")


def run(queue, send):
    return asyncio.run(send_back_items(queue, send))


def test_sends_a_checked_message_and_forgets_the_token():
    sent = []

    async def send(case, body):
        check_body("approval_result", body)
        sent.append((case, body))
        return "accepted"

    queue = Queue([(7, SRS, "tok.en-1"), (8, TEXT, "other")])
    assert run(queue, send) == [("7", "approval accepted")]
    assert sent == [("C1", {"item": "srs", "item_version": 2, "decision": "approved",
                            "approval_token": "tok.en-1"})]
    assert queue.cleared == [7]


def test_back_office_down_keeps_the_token():
    async def send(case, body):
        raise ConnectionError("down")

    queue = Queue([(7, SRS, "tok")])
    assert run(queue, send) == [("7", "will retry: ConnectionError")]
    assert queue.cleared == []


def test_rejected_message_is_not_kept():
    async def send(case, body):
        return "rejected"

    queue = Queue([(7, SRS, "tok")])
    run(queue, send)
    assert queue.cleared == []  # not accepted: tried again next pass


def test_unusable_token_is_refused_and_cleared():
    async def send(case, body):
        raise AssertionError("must not be sent")

    queue = Queue([(7, SRS, "bad token!")])
    assert run(queue, send)[0][1].startswith("refused")
    assert queue.cleared == [7] and queue.audit.rows