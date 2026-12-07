"""Free tests: the plain SRS is queued once, and sent with a code only after approval."""

import sqlite3
from types import SimpleNamespace

from services.front_desk import plain_srs
from services.front_desk.plain_srs import PlainSrs, act_on_plain
from shared.auth import Denied
from shared.auth.approvals import Target

BODY = {"srs_version": 1, "lines": ["What we understood", "- A small cafe",
                                    "What we will build new", "- Reward points for regulars"]}


class Audit:
    def __init__(self):
        self.rows = []

    def append(self, *args, **kwargs):
        self.rows.append(args)


class Queue:
    def __init__(self, ready=()):
        self.added, self._ready, self.cleared = [], list(ready), []
        self.audit, self.approvals = Audit(), object()

    def add(self, *args):
        self.added.append(args)
        return 1, None

    def ready(self):
        return list(self._ready)

    def content(self, number):
        return "Subject: x [C1]\nhi\n"

    def clear(self, number):
        self.cleared.append(number)


def desk(tmp_path, queue):
    path = tmp_path / "m.db"
    sqlite3.connect(path).close()
    return SimpleNamespace(intake=SimpleNamespace(db_path=path), queue=queue, audit=Audit())


def test_queued_once_for_a_human(tmp_path):
    queue = Queue()
    plain = PlainSrs(desk(tmp_path, queue))
    assert plain.build("C1", BODY) == "queued"
    assert plain.build("C1", BODY) == "already queued"
    action, case, item, text, who = queue.added[0]
    assert (action, case, item, who) == ("approve_outgoing", "C1", "srs_plain", {"system"})
    assert "Reward points for regulars" in text and "code" in text.lower()
    assert len(queue.added) == 1


def test_bad_words_are_not_queued(tmp_path):
    queue = Queue()
    result = PlainSrs(desk(tmp_path, queue)).build(
        "C1", {"srs_version": 1, "lines": ["Visit http://example.com now"]})
    assert result.startswith("needs human") and queue.added == []


class Client:
    def __init__(self):
        self.codes = []

    def send_code(self, target):
        self.codes.append(target.case_id)


TARGET = Target("approve_outgoing", "C1", "srs_plain", 1, "h")


def test_sent_then_code_then_forgotten(monkeypatch):
    sent = []
    monkeypatch.setattr(plain_srs.outbound, "send", lambda *a: sent.append(a))
    queue, client = Queue([(4, TARGET, "tok"),
                           (5, Target("approve_outgoing", "C1", "offer", 1, "h"), "t2")]), Client()
    assert act_on_plain(client, queue, None, None) == [(4, "sent with code")]
    assert len(sent) == 1 and client.codes == ["C1"] and queue.cleared == [4]


def test_refusal_gives_no_code(monkeypatch):
    def refuse(*a):
        raise Denied("not the approved message")

    monkeypatch.setattr(plain_srs.outbound, "send", refuse)
    queue, client = Queue([(4, TARGET, "tok")]), Client()
    assert act_on_plain(client, queue, None, None)[0][1].startswith("refused")
    assert client.codes == [] and queue.cleared == [4] and queue.audit.rows