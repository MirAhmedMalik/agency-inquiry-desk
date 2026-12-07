"""Free tests: a client reply to a sent offer reopens Discovery once (5 rounds in total)."""

import sqlite3

from services.front_desk.demo_reopen import reopen_if_demo


class Cases:
    def __init__(self, status="confirmed", extra=0):
        self.data = {"status": status, "extra": extra}
        self.reopened = 0

    def state(self, case):
        return dict(self.data)

    def reopen_after_demo(self, case):
        self.reopened += 1
        self.data.update(status="asking", extra=1)


class Client:
    def __init__(self, ok=False):
        self.ok = ok

    def is_approved(self, case, item):
        return self.ok


def make(tmp_path, offer="used", accepted=False):
    path = tmp_path / "d.db"
    raw = sqlite3.connect(path)
    raw.execute("CREATE TABLE IF NOT EXISTS approvals (case_id TEXT, item TEXT, version INTEGER, status TEXT)")
    if offer:
        raw.execute("INSERT INTO approvals VALUES ('C-1', 'offer', 1, ?)", (offer,))
    if accepted:
        raw.execute("CREATE TABLE IF NOT EXISTS accepted (case_id TEXT, version INTEGER)")
        raw.execute("INSERT INTO accepted VALUES ('C-1', 1)")
    raw.commit()
    raw.close()
    return path


def test_reopens_once_after_a_sent_offer(tmp_path):
    path, cases = make(tmp_path), Cases()
    assert reopen_if_demo(path, cases, Client(), "C-1") is True
    assert cases.data == {"status": "asking", "extra": 1}
    assert reopen_if_demo(path, cases, Client(), "C-1") is False
    assert cases.reopened == 1
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT case_id FROM demo_reopens").fetchall() == [("C-1",)]


def test_no_reopen_when_the_offer_was_not_sent(tmp_path):
    for status in ("pending", "approved", None):
        folder = tmp_path / str(status)
        folder.mkdir()
        cases = Cases()
        assert reopen_if_demo(make(folder, offer=status), cases, Client(), "C-1") is False
        assert cases.reopened == 0


def test_no_reopen_when_discovery_is_not_confirmed(tmp_path):
    for status in ("asking", "summary", "needs_human"):
        folder = tmp_path / status
        folder.mkdir()
        cases = Cases(status=status)
        assert reopen_if_demo(make(folder), cases, Client(), "C-1") is False
        assert cases.reopened == 0


def test_no_reopen_after_the_client_approved_or_the_srs_started(tmp_path):
    first = tmp_path / "a"
    first.mkdir()
    cases = Cases()
    assert reopen_if_demo(make(first), cases, Client(ok=True), "C-1") is False
    second = tmp_path / "b"
    second.mkdir()
    assert reopen_if_demo(make(second, accepted=True), cases, Client(), "C-1") is False
    assert cases.reopened == 0