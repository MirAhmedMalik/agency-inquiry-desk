import asyncio
import json
from datetime import datetime, timezone
from types import SimpleNamespace

import httpx
import pytest

from services.back_office.fake_agent import make_handler
from shared.a2a.envelope import seal, sign_text
from shared.a2a.inbox import Inbox
from shared.a2a.messages import BACK, FRONT, MANAGEMENT, TYPES, Rejected
from shared.a2a.signing import create_keys, load_private, load_publics
from shared.a2a.transport import build_app, deliver
from shared.audit import AuditLog
from shared.clock import FakeClock
from shared.control import Control
from shared.database import create_database

BRIEF = {"summary": "fake cafe", "needs": ["online orders"], "brief_version": 1}
SAMPLES = {
    "new_case_brief": BRIEF,
    "matching_result": {"solution": "none", "items": ["R1|must|gap||0.0,0.0,0.0|||m"],
                        "flags": ["none"], "reviews": ["none"]},
    "srs_ready": {"document_id": "srs-1", "srs_version": 1},
    "client_question": {"question_id": "q1", "question": "How many tables?"},
    "client_answer": {"question_id": "q1", "answer": "Ten"},
    "offer_accepted": {"offer_version": 1},
    "srs_plain": {"srs_version": 1, "lines": ["What we understood", "- A small cafe"]},
    "srs_client_approved": {"srs_version": 1},
    "change_quote": {"change": 1, "solution": "none",
                     "items": ["R1|must|gap||0.0,0.0,0.0|||m"], "flags": ["none"],
                     "reviews": ["none"]},
    "approval_result": {"item": "proposal-1", "item_version": 1, "decision": "approved",
                        "approval_token": "placeholder"},
    "change_request": {"description": "also bookings"},
    "stop_case": {"action": "stop", "reason": "test"},
}


@pytest.fixture
def world(tmp_path):
    create_keys(tmp_path / "keys")
    create_database(tmp_path / "main.db")
    control = Control(tmp_path / "main.db")
    clock = FakeClock(datetime(2026, 11, 27, 6, 0, tzinfo=timezone.utc))
    audit = AuditLog.create(tmp_path / "audit.db", tmp_path / "audit.key", clock)
    keys = {p: load_private(tmp_path / "keys", p) for p in (FRONT, BACK, MANAGEMENT)}
    inbox = {s: Inbox(s, tmp_path / f"{s}.db", load_publics(tmp_path / "keys"), audit, clock)
             for s in (FRONT, BACK)}

    def make(message_type="new_case_brief", body=BRIEF, sender=FRONT, recipient=BACK,
             case_id="C-1", signer=None):
        return seal(keys[signer or sender], message_type=message_type, sender=sender,
                    recipient=recipient, case_id=case_id, body=body, clock=clock)

    return SimpleNamespace(clock=clock, audit=audit, keys=keys, inbox=inbox, make=make,
                           control=control)


def test_every_allowed_type_passes(world):
    assert set(SAMPLES) == set(TYPES)
    for name, kind in TYPES.items():
        for recipient in kind.recipients:
            wire = world.make(name, SAMPLES[name], kind.sender, recipient)
            assert world.inbox[recipient].receive(wire)[0] == "accepted", name


def test_repeated_id_is_ignored(world):
    wire = world.make()
    assert world.inbox[BACK].receive(wire)[0] == "accepted"
    assert world.inbox[BACK].receive(wire) == ("duplicate", None)
    assert len(world.inbox[BACK].messages()) == 1


@pytest.mark.parametrize("change", [
    {"message_type": "send_email"},                       # unknown type
    {"case_id": "ali@example.com"},                       # not a case number
    {"body": {**BRIEF, "extra": "x"}},                    # extra field
    {"body": {"summary": "x"}},                           # missing field
    {"body": {**BRIEF, "summary": "x" * 2001}},           # too long
    {"body": {**BRIEF, "needs": ["x"] * 21}},             # too many
    {"body": {**BRIEF, "summary": "a\x00b"}},             # control character
    {"body": {**BRIEF, "summary": 5}},                    # wrong kind of value
    {"signer": BACK},                                     # signed with another key
    {"sender": BACK},                                     # wrong direction
    {"recipient": FRONT},                                 # meant for another service
    {"sender": MANAGEMENT},                               # management may only stop
    {"sender": "client", "signer": FRONT},                # unknown sender
])
def test_anything_else_is_rejected(world, change):
    with pytest.raises(Rejected):
        world.inbox[BACK].receive(world.make(**change))
    assert world.inbox[BACK].messages() == []
    assert world.audit.read(viewer="test")[-2]["result"] == "rejected"


def test_changed_text_and_junk_are_rejected(world):
    wire = world.make()
    for bad in ({**wire, "signed": wire["signed"].replace("C-1", "C-2")},
                {**wire, "extra": "x"}, {"signed": "[]", "signature": "AA=="},
                {"signed": "{", "signature": "AA=="}, {}, "text", None):
        with pytest.raises(Rejected):
            world.inbox[BACK].receive(bad)


def test_expired_message_is_rejected(world):
    wire = world.make()
    world.clock.advance(minutes=10)
    with pytest.raises(Rejected, match="expired"):
        world.inbox[BACK].receive(wire)


def test_long_life_message_is_rejected_even_if_signed(world):
    content = json.loads(world.make()["signed"])
    content["expires"] = "2027-01-01T00:00:00+00:00"
    with pytest.raises(Rejected, match="times"):
        world.inbox[BACK].receive(sign_text(world.keys[FRONT], json.dumps(content)))


def test_round_trip_over_real_a2a_with_the_fake_agent(world):
    """Both A2A apps run in memory: no network port is opened."""
    async def run():
        front_app = build_app(FRONT, "http://127.0.0.1:8701/", world.inbox[FRONT], world.control)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(front_app)) as to_front:
            async def send_back(url, wire):
                return await deliver(url, wire, to_front)

            handler = make_handler(world.keys[BACK], "http://127.0.0.1:8701/", send_back,
                                   world.clock)
            back_app = build_app(BACK, "http://127.0.0.1:8702/", world.inbox[BACK], world.control,
                                 handler)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(back_app)) as to_back:
                wire = world.make()
                forged = {**world.make(), "signature": wire["signature"]}
                results = [await deliver("http://127.0.0.1:8702/", w, to_back)
                           for w in (wire, wire, forged)]
                big = await to_back.post("http://127.0.0.1:8702/", content=b"x" * 200_000)
                wrong_host = await to_back.get("http://evil.test/.well-known/agent-card.json")
                return results, big.status_code, wrong_host.status_code

    results, big, wrong_host = asyncio.run(run())
    assert results == ["accepted", "duplicate", "rejected"]
    assert (big, wrong_host) == (413, 400)
    assert world.inbox[FRONT].messages() == [("C-1", "matching_result", "new")]
    assert world.inbox[BACK].messages() == [("C-1", "new_case_brief", "done")]
    assert world.audit.verify() == []


def test_stop_holds_messages_in_the_queue(world):
    """A stop message from management pauses that case in the services."""
    async def run():
        app = build_app(BACK, "http://127.0.0.1:8702/", world.inbox[BACK], world.control,
                        ran.append)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app)) as http:
            for wire in (world.make("stop_case", SAMPLES["stop_case"], MANAGEMENT), world.make()):
                assert await deliver("http://127.0.0.1:8702/", wire, http) == "accepted"

    ran = []
    asyncio.run(run())
    assert ran == []
    assert world.inbox[BACK].messages() == [("C-1", "stop_case", "done"),
                                           ("C-1", "new_case_brief", "new")]
