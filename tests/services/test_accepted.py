"""Free tests: offer_accepted is sent once per offer version, only after the client's code."""

import asyncio
import sqlite3

from services.front_desk.accepted import send_accepted


class Client:
    def __init__(self, ok):
        self.ok = ok

    def is_approved(self, case, item):
        return self.ok


def db(tmp_path):
    path = tmp_path / "m.db"
    raw = sqlite3.connect(path)
    raw.execute("CREATE TABLE approvals (case_id TEXT, item TEXT, version INTEGER)")
    raw.executemany("INSERT INTO approvals VALUES (?,?,?)",
                    [("C1", "offer", 1), ("C1", "offer", 2), ("C2", "srs", 1)])
    raw.commit()
    raw.close()
    return path


def test_sent_once_for_the_newest_version(tmp_path):
    sent, path = [], db(tmp_path)

    async def send(case, body):
        sent.append((case, body))
        return "accepted"

    first = asyncio.run(send_accepted(Client(True), path, send))
    second = asyncio.run(send_accepted(Client(True), path, send))
    assert first == [("C1", "offer_accepted accepted")] and second == []
    assert sent == [("C1", {"offer_version": 2})]


def test_nothing_before_the_client_approves(tmp_path):
    async def send(case, body):
        raise AssertionError("must not be sent")

    assert asyncio.run(send_accepted(Client(False), db(tmp_path), send)) == []


def test_back_office_down_is_retried(tmp_path):
    async def send(case, body):
        raise ConnectionError("down")

    assert asyncio.run(send_accepted(Client(True), db(tmp_path), send)) == [
        ("C1", "will retry: ConnectionError")]