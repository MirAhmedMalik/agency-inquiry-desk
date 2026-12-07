"""Free tests: an approval parks its token encrypted, so the Front Desk can use it once."""

import pytest

from shared.auth import Denied
from services.front_desk.actions import act_on_ready
from shared.database import connect
from tests.services.test_approvals import world  # noqa: F401  (pytest fixture)

NOTE = "Subject: Hello [C-1]\nThank you for your email.\n"


def test_approval_parks_token_encrypted(world):
    number, target = world.queue.add("approve_outgoing", "C-1", "note", NOTE, {"discovery"})
    token = world.approve(number)
    with connect(world.queue.db_path) as db:
        stored = db.execute("SELECT token FROM ready_actions WHERE approval_id = ?",
                            (number,)).fetchone()[0]
    assert token not in stored  # never kept as plain text
    assert world.queue.ready() == [(number, target, token)]
    world.queue.clear(number)
    assert world.queue.ready() == []


def test_rejection_parks_nothing(world):
    number, _ = world.queue.add("approve_outgoing", "C-1", "note", NOTE, {"discovery"})
    session = world.login()
    shown = world.queue.view(session, number)
    world.queue.decide(session, number, shown["content_hash"], False, "wrong tone")
    assert world.queue.ready() == []


def test_new_version_makes_parked_token_useless(world):
    number, target = world.queue.add("approve_outgoing", "C-1", "note", NOTE, {"discovery"})
    world.approve(number)
    world.queue.add("approve_outgoing", "C-1", "note", NOTE + "Changed.\n", {"discovery"})
    (_, parked_target, token), = world.queue.ready()
    with pytest.raises(Denied):
        world.queue.approvals.consume(token, parked_target, "sender")

def test_approved_draft_is_sent_once(world):
    number, _ = world.queue.add("approve_outgoing", "C-1", "note", NOTE, {"discovery"})
    world.approve(number)
    out = world.path / "outbox"
    assert act_on_ready(world.queue, world.intake, out) == [(number, "sent")]
    assert (out / "C-1-note-v1.eml").exists()
    assert act_on_ready(world.queue, world.intake, out) == []  # never twice


def test_void_token_is_refused_and_cleared(world):
    number, _ = world.queue.add("approve_outgoing", "C-1", "note", NOTE, {"discovery"})
    world.approve(number)
    world.queue.add("approve_outgoing", "C-1", "note", NOTE + "Changed.\n", {"discovery"})
    (n, result), = act_on_ready(world.queue, world.intake, world.path / "outbox")
    assert n == number and result.startswith("refused")
    assert not (world.path / "outbox" / "C-1-note-v1.eml").exists()
    assert world.queue.ready() == []


def test_offers_stay_parked_for_the_offer_step(world):
    number, _ = world.queue.add("approve_outgoing", "C-1", "offer", NOTE, {"proposal_writer"})
    world.approve(number)
    assert act_on_ready(world.queue, world.intake, world.path / "outbox") == []
    assert [r[0] for r in world.queue.ready()] == [number]