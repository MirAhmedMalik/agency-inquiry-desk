"""Free tests: the offer goes out only when BOTH approvals are ready, and only once."""

from pathlib import Path

from services.front_desk.offers import OfferStore, act_on_offers
from shared.auth import Denied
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


class Client:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def send_offer(self, price_token, price_target, message_token, target, text, attachments):
        if self.fail:
            raise Denied("not the approved offer")
        self.calls.append((price_token, message_token, text, attachments))


PRICE = Target("approve_price", "C1", "price", 1, "p")
OFFER = Target("approve_outgoing", "C1", "offer", 1, "o")


def store(tmp_path, number=2, price_number=1):
    s = OfferStore(tmp_path / "o.db")
    s.put("C1", number=number, price_number=price_number, quote_hash="h",
          text="Subject: x [C1]\nhi\n", attachments=(Path("a.pdf"),))
    return s


def test_sends_once_when_both_ready(tmp_path):
    queue, client = Queue([(1, PRICE, "tp"), (2, OFFER, "tm")]), Client()
    assert act_on_offers(client, queue, store(tmp_path)) == [(2, "offer sent")]
    assert client.calls == [("tp", "tm", "Subject: x [C1]\nhi\n", (Path("a.pdf"),))]
    assert sorted(queue.cleared) == [1, 2]


def test_waits_for_the_price_approval(tmp_path):
    queue, client = Queue([(2, OFFER, "tm")]), Client()
    assert act_on_offers(client, queue, store(tmp_path)) == []
    assert client.calls == [] and queue.cleared == []


def test_stale_offer_is_dropped_not_sent(tmp_path):
    queue, client = Queue([(1, PRICE, "tp"), (9, OFFER, "tm")]), Client()
    assert act_on_offers(client, queue, store(tmp_path)) == [(9, "stale offer dropped")]
    assert client.calls == [] and queue.cleared == [9]


def test_old_price_is_not_used(tmp_path):
    queue, client = Queue([(5, PRICE, "tp"), (2, OFFER, "tm")]), Client()
    assert act_on_offers(client, queue, store(tmp_path)) == []
    assert client.calls == [] and queue.cleared == [5]


def test_refusal_is_audited_and_tokens_forgotten(tmp_path):
    queue = Queue([(1, PRICE, "tp"), (2, OFFER, "tm")])
    result = act_on_offers(Client(fail=True), queue, store(tmp_path))
    assert result == [(2, "refused: not the approved offer")]
    assert sorted(queue.cleared) == [1, 2] and queue.audit.rows