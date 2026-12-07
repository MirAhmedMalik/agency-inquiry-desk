"""Free tests: the client's code for the plain SRS reaches the Back Office once."""

import asyncio
import sqlite3
from types import SimpleNamespace

from services.back_office import work
from services.back_office.srs_approval import accept_client
from services.front_desk.accepted import send_srs_approved


class Client:
    def __init__(self, ok):
        self.ok, self.asked = ok, []

    def is_approved(self, case, item):
        self.asked.append(item)
        return self.ok


def db(tmp_path):
    path = tmp_path / "m.db"
    raw = sqlite3.connect(path)
    raw.execute("CREATE TABLE IF NOT EXISTS plain_srs (case_id TEXT NOT NULL,"
                " version INTEGER NOT NULL, PRIMARY KEY (case_id, version))")
    raw.executemany("INSERT OR IGNORE INTO plain_srs VALUES (?,?)", [("C1", 1), ("C1", 2)])
    raw.commit()
    raw.close()
    return path


def test_sent_once_for_the_newest_version(tmp_path):
    sent, path = [], db(tmp_path)

    async def send(case, body):
        sent.append((case, body))
        return "accepted"

    client = Client(True)
    first = asyncio.run(send_srs_approved(client, path, send))
    second = asyncio.run(send_srs_approved(client, path, send))
    assert first == [("C1", "srs_client_approved accepted")] and second == []
    assert sent == [("C1", {"srs_version": 2})] and set(client.asked) == {"srs_plain"}


def test_nothing_before_the_code_and_retry_when_down(tmp_path):
    async def never(case, body):
        raise AssertionError("must not be sent")

    assert asyncio.run(send_srs_approved(Client(False), db(tmp_path), never)) == []

    async def down(case, body):
        raise ConnectionError("down")

    assert asyncio.run(send_srs_approved(Client(True), db(tmp_path), down)) == [
        ("C1", "will retry: ConnectionError")]


def flow(state, version=2):
    calls = []
    return SimpleNamespace(status=lambda case: {"state": state, "version": version},
                           record_client=lambda case, ok: calls.append(ok) or "qa"), calls


def test_back_office_moves_to_qa_only_for_the_newest_version():
    f, calls = flow("client_approval")
    assert accept_client(f, "C1", {"srs_version": 2}) == "qa" and calls == [True]
    f, calls = flow("client_approval")
    assert accept_client(f, "C1", {"srs_version": 1}).startswith("skipped") and calls == []
    f, calls = flow("qa")
    assert accept_client(f, "C1", {"srs_version": 2}).startswith("skipped") and calls == []


def test_handler_records_the_client_approval(monkeypatch):
    seen = []
    monkeypatch.setattr(work, "accept_client", lambda *a: seen.append(a[1]) or "qa")

    class Audit:
        def append(self, *args, **kwargs):
            pass

    handler = work.make_handler("key", "http://front", SimpleNamespace(audit=Audit()),
                                flow=object(), inbox_db="x")
    asyncio.run(handler({"type": "srs_client_approved", "case_id": "C1",
                         "body": {"srs_version": 1}}))
    assert seen == ["C1"]