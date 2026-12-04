"""Free tests: an approval parks its token encrypted, so the Front Desk can use it once."""

import pytest

from shared.auth import Denied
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