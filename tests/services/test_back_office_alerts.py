"""Free tests: the Back Office handler raises a dashboard alert when the SRS build or the
matching of a brief needs a human. Stand-ins for everything except the real alerts table."""

import asyncio
from types import SimpleNamespace

from services.back_office import work
from shared.database import connect, create_database


class Audit:
    def append(self, *args, **kwargs):
        pass


class Flow:
    def __init__(self, db_path):
        self.db_path = db_path

    def status(self, case):
        return {"state": "x", "version": 0}


def alerts(path):
    with connect(path) as db:
        return db.execute("SELECT kind, detail FROM alerts ORDER BY id").fetchall()


def make_db(tmp_path):
    path = tmp_path / "main.db"
    create_database(path)
    return path


def test_build_srs_needs_human_raises_an_alert(monkeypatch, tmp_path):
    path = make_db(tmp_path)

    async def send(url, wire):
        return "accepted"

    monkeypatch.setattr(work, "build_srs", lambda *a: "needs human: writer: empty")
    handler = work.make_handler("key", "http://front", SimpleNamespace(audit=Audit()), send=send,
                                flow=Flow(path), inbox_db="x")
    asyncio.run(handler({"type": "offer_accepted", "case_id": "C-1", "body": {"offer_version": 1}}))
    found = alerts(path)
    assert len(found) == 1 and found[0][0] == "needs_human"
    assert "C-1" in found[0][1] and "SRS build" in found[0][1]


def test_brief_with_no_reply_raises_an_alert(monkeypatch, tmp_path):
    path = make_db(tmp_path)

    async def send(url, wire):
        return "accepted"

    monkeypatch.setattr(work, "answer_brief", lambda *a: None)
    office = SimpleNamespace(audit=Audit(), results=SimpleNamespace(db_path=path))
    handler = work.make_handler("key", "http://front", office, send=send, flow=Flow(path),
                                inbox_db="x")
    body = {"summary": "A cafe app", "needs": ["orders"], "brief_version": 2}
    asyncio.run(handler({"type": "new_case_brief", "case_id": "C-2", "body": body}))
    found = alerts(path)
    assert len(found) == 1 and found[0][0] == "needs_human"
    assert "C-2" in found[0][1] and "brief 2" in found[0][1]