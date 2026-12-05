"""Free tests: offer_accepted builds the SRS and sends srs_ready. All parts are stand-ins."""

import asyncio
from types import SimpleNamespace

from services.back_office import work


class Audit:
    def append(self, *args, **kwargs):
        pass


class Flow:
    def __init__(self, version):
        self.version = version

    def status(self, case):
        return {"state": "x", "version": self.version}


def run(monkeypatch, version, built="submitted", answer="accepted"):
    sent = []

    async def send(url, wire):
        sent.append((url, wire))
        return answer

    monkeypatch.setattr(work, "build_srs", lambda *a: built)
    monkeypatch.setattr(work, "seal", lambda *a, **k: k)
    handler = work.make_handler("key", "http://front", SimpleNamespace(audit=Audit()), send=send,
                                flow=Flow(version), inbox_db="x")
    content = {"type": "offer_accepted", "case_id": "C1", "body": {"offer_version": 1}}
    return sent, handler(content)


def test_sends_srs_ready_with_the_saved_version(monkeypatch):
    sent, job = run(monkeypatch, 1)
    asyncio.run(job)
    assert sent[0][0] == "http://front"
    wire = sent[0][1]
    assert wire["message_type"] == "srs_ready" and wire["case_id"] == "C1"
    assert wire["body"] == {"document_id": "C1", "srs_version": 1}


def test_needs_human_sends_nothing(monkeypatch):
    sent, job = run(monkeypatch, 0, built="needs human: writer")
    asyncio.run(job)
    assert sent == []


def test_front_desk_refusal_keeps_the_message_new(monkeypatch):
    sent, job = run(monkeypatch, 1, answer="rejected")
    try:
        asyncio.run(job)
        raise AssertionError("should have raised")
    except RuntimeError:
        pass