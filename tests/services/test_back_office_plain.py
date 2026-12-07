"""Free test: an approved SRS makes the Back Office send srs_plain to the Front Desk."""

import asyncio
from types import SimpleNamespace

from services.back_office import work
from shared.database import connect, create_database


class Audit:
    def append(self, *args, **kwargs):
        pass


def run(monkeypatch, state, body, db_path):
    sent = []

    async def send(url, wire):
        sent.append(wire)
        return "accepted"

    monkeypatch.setattr(work, "accept_internal", lambda *a: "client_approval")
    monkeypatch.setattr(work, "plain_body", lambda *a: body)
    monkeypatch.setattr(work, "seal", lambda *a, **k: k)
    flow = SimpleNamespace(status=lambda case: {"state": state}, db_path=db_path)
    handler = work.make_handler("key", "http://front", SimpleNamespace(audit=Audit()),
                                send=send, flow=flow, inbox_db="x")
    asyncio.run(handler({"type": "approval_result", "case_id": "C1",
                         "body": {"item": "srs", "decision": "approved"}}))
    return sent


def make_db(tmp_path):
    path = tmp_path / "main.db"
    create_database(path)
    return path


def test_sends_the_plain_srs(monkeypatch, tmp_path):
    body = {"srs_version": 1, "lines": ["a"]}
    sent = run(monkeypatch, "client_approval", body, make_db(tmp_path))
    assert sent[0]["message_type"] == "srs_plain" and sent[0]["body"] == body


def test_too_long_or_wrong_state_sends_nothing(monkeypatch, tmp_path):
    path = make_db(tmp_path)
    assert run(monkeypatch, "client_approval", None, path) == []
    assert run(monkeypatch, "qa", {"srs_version": 1, "lines": ["a"]}, path) == []
    with connect(path) as db:
        alerts = db.execute("SELECT kind, detail FROM alerts").fetchall()
    assert len(alerts) == 1 and alerts[0][0] == "needs_human" and "too long" in alerts[0][1]