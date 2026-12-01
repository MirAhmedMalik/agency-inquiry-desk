"""Free tests: planted SRS errors are caught; every loop stops at its limit."""

import dataclasses
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from services.back_office.agents import ops_review, qa_reviewer, srs_writer
from services.back_office.agents.qa_reviewer import Problem
from services.back_office.srs import model
from services.back_office.srs.flow import SrsFlow
from shared.approval_queue import ApprovalQueue
from shared.audit import AuditLog
from shared.auth import Denied, rules
from shared.auth.approvals import Approvals
from shared.auth.secrets_tools import totp_code
from shared.auth.staff import StaffAuth, create_encryption_key
from shared.catalog import Catalog
from shared.clock import FakeClock
from shared.database import connect, create_database
from shared.llm import LLMPaused
from tests.services.test_discovery import FakeLLM
from tests.services.test_money import QUOTE

CATALOG = Catalog()
PASSWORD = "fake-test-password-1"  # pragma: allowlist secret
GOOD = {"why": "Regular guests should come back.",
        "test": "After a guest pays for five orders, the guest sees one reward point added.",
        "plain": "Your regular guests collect points."}
WORDS = {"gaps": {"R3": GOOD}, "assumptions": ["Points never expire."],
         "open_questions": ["Can points be used for part of a bill?"]}


def srs(version=1, words=WORDS, quote=QUOTE):
    return model.build(CATALOG, quote, version, "A small cafe", "Get orders by phone", words,
                       ["budget is tight"])


def with_gap(**changes):
    first = srs()
    return dataclasses.replace(
        first, gaps=(dataclasses.replace(first.gaps[0], **changes),))


@pytest.fixture
def world(tmp_path):
    create_database(tmp_path / "main.db")
    create_encryption_key(tmp_path / "field.key")
    clock = FakeClock(datetime(2026, 12, 2, 6, 0, tzinfo=timezone.utc))
    audit = AuditLog.create(tmp_path / "audit.db", tmp_path / "audit.key", clock)
    auth = StaffAuth(tmp_path / "main.db", tmp_path / "field.key", audit, clock)
    secrets = {n: auth.bootstrap_owner(n, PASSWORD) for n in ("owner_a", "owner_b")}
    with connect(auth.db_path) as db:
        for role in rules()["roles"][1:]:
            secrets[role] = auth._insert(db, role, PASSWORD, [role])
    from cryptography.fernet import Fernet
    queue = ApprovalQueue(Approvals(auth), Fernet(Fernet.generate_key()))
    flow = SrsFlow(tmp_path / "main.db", auth, queue)

    def login(name):
        clock.advance(seconds=30)
        return auth.login(name, PASSWORD,
                          totp_code(secrets[name], int(clock.now().timestamp()) // 30))

    return SimpleNamespace(flow=flow, queue=queue, login=login, clock=clock, audit=audit)


def code_problems(document, quote=QUOTE):
    return qa_reviewer.code_checks(document, quote, CATALOG)


# ---------- the two versions ----------

def test_a_clean_srs_has_no_code_problems_and_ten_sections():
    assert code_problems(srs()) == []
    text = model.render_technical(srs())
    for number in range(1, 11):
        assert any(line.startswith(f"{number}. ") or line.startswith(f"{number}. and")
                   for line in text.splitlines()) or number in (4,)
    assert "similar to PP-01" in text and "R3" in text


def test_both_versions_come_from_one_source():
    original = srs()
    changed = with_gap(plain="Guests earn stamps.", test="A guest with five orders sees a stamp.")
    assert original.gaps[0].plain in model.render_plain(original)
    assert "Guests earn stamps." in model.render_plain(changed)
    assert "A guest with five orders sees a stamp." in model.render_technical(changed)
    assert "Guests earn stamps." not in model.render_technical(original)
    assert all(g.test not in model.render_plain(original) for g in original.gaps)


# ---------- planted errors ----------

@pytest.mark.parametrize("planted,expected", [
    (with_gap(test=""), "no test"),
    (with_gap(test="It works well"), "vague"),
    (with_gap(test="The reward screen should be user friendly for every guest here"), "vague"),
    (with_gap(why=""), "no reason"),
    (with_gap(priority="maybe"), "priority"),
    (with_gap(hours=(1, 2, 3)), "hours differ"),
    (dataclasses.replace(srs(), business=""), "business"),
    (dataclasses.replace(srs(), estimate=()), "no estimate"),
    (dataclasses.replace(srs(), not_included=()), "section 6"),
    (dataclasses.replace(srs(), gaps=()), "do not match"),
])
def test_planted_srs_errors_are_caught(planted, expected):
    assert any(expected in p.text for p in code_problems(planted)), expected


def test_a_repeated_requirement_is_a_conflict():
    first = srs()
    twin = dataclasses.replace(first.gaps[0], req="R4")
    both = dataclasses.replace(first, gaps=(first.gaps[0], twin))
    assert "conflict" in [p.kind for p in code_problems(both)]


def test_a_changed_price_is_caught():
    options = dict(QUOTE.options)
    options["complete"] = dataclasses.replace(options["complete"], price=1)
    bad = dataclasses.replace(QUOTE, options=options)
    with pytest.raises(Exception):
        srs(quote=bad)           # cannot even be built
    assert any("price list" in p.text for p in code_problems(srs(), bad))


def test_the_ai_reviewer_adds_problems_and_failing_safe():
    one = {"problems": [{"req": "R3", "kind": "conflict", "text": "disagrees with R1"}]}
    found = qa_reviewer.review(FakeLLM(one), "C-1", srs(), QUOTE, CATALOG, only=["R3"])
    assert [p.source for p in found] == ["ai"]

    class Down:
        def complete(self, request):
            raise LLMPaused("down")

    found = qa_reviewer.review(Down(), "C-1", srs(), QUOTE, CATALOG)
    assert found and "could not run" in found[0].text           # never passes unchecked
    junk = qa_reviewer.review(FakeLLM({"problems": ["x"]}), "C-1", srs(), QUOTE, CATALOG)
    assert junk and "could not be read" in junk[0].text


def test_writer_text_must_cover_exactly_the_gaps_and_be_plain():
    def write(**changes):
        reply = {"gaps": [{"req": "R3", **GOOD}], "assumptions": [], "open_questions": [],
                 **changes}
        return srs_writer.write(FakeLLM(reply), "C-1", "cafe", "goal", QUOTE)

    assert write()[0]["gaps"]["R3"] == GOOD
    for bad in ({"gaps": []}, {"gaps": [{"req": "R9", **GOOD}]},
                {"gaps": [{"req": "R3", **GOOD, "plain": "Costs PKR 500."}]},
                {"gaps": [{"req": "R3", **GOOD, "test": " "}]},
                {"assumptions": ["x"] * 7}):
        assert write(**bad)[0] is None


def test_ops_questions_are_checked_and_client_ones_affect_the_client():
    def run(*questions):
        return ops_review.review(FakeLLM({"questions": list(questions)}), "C-1", srs())

    q = {"req": "R3", "to": "client", "text": "Do points expire?", "affects_client": False}
    assert run(q)[0].affects_client is True
    assert run() == []
    for bad in ({**q, "to": "everyone"}, {**q, "text": ""}, {"req": "R3"}):
        assert run(bad) is None


# ---------- the path and its loops ----------

def to_internal(world, version=1, document=None):
    world.flow.submit("C-1", document or srs(version))
    world.flow.cse_review(world.login("cse"), "C-1", True)
    return world.flow.request_internal("C-1", model.render_technical(document or srs(version)))


def approve(world, number, who="approver"):
    session = world.login(who)
    shown = world.queue.view(session, number)
    world.clock.advance(minutes=1)
    return world.queue.decide(session, number, shown["content_hash"], True)


def test_the_whole_path_reaches_ready_only_with_every_signoff(world):
    flow = world.flow
    number, _ = to_internal(world)
    with pytest.raises(Denied, match="not approved"):
        flow.record_internal("C-1", True)
    approve(world, number)
    assert flow.record_internal("C-1", True) == "client_approval"
    assert flow.record_client("C-1", True) == "qa"
    assert flow.record_qa("C-1", []) == "qa_clean"
    assert flow.qa_signoff(world.login("qa_lead"), "C-1") == "ops"
    flow.record_ops("C-1", [])
    assert not flow.can_hand_off("C-1")
    assert flow.ops_signoff(world.login("ops_lead"), "C-1") == "ready"
    assert flow.can_hand_off("C-1") and world.audit.verify() == []


def test_roles_and_four_eyes_hold_on_the_path(world):
    world.flow.submit("C-1", srs())
    for who in ("approver", "viewer", "owner_a"):
        with pytest.raises(Denied):
            world.flow.cse_review(world.login(who), "C-1", True)
    world.flow.cse_review(world.login("cse"), "C-1", True)
    number, _ = world.flow.request_internal("C-1", "text")
    with pytest.raises(Denied):                       # the CSE role cannot approve an SRS
        world.queue.view(world.login("cse"), number)
    with pytest.raises(Denied):                       # steps cannot be skipped
        world.flow.qa_signoff(world.login("qa_lead"), "C-1")


def test_a_new_version_voids_every_signoff(world):
    number, _ = to_internal(world)
    approve(world, number)
    world.flow.record_internal("C-1", True)
    assert world.flow.signed("C-1", "approver")
    # the client asks for changes: back to drafting, then version 2
    world.flow.record_client("C-1", False, "also bookings")
    changed = world.flow.submit("C-1", with_gap_version(2), srs())
    assert changed == ["R3"]
    assert not world.flow.signed("C-1", "approver") and not world.flow.signed("C-1", "cse")
    assert world.flow.status("C-1")["state"] == "cse_review"
    assert world.flow.load("C-1", 1)["srs"]["version"] == 1       # nothing overwritten
    with pytest.raises(Denied, match="not expected"):
        world.flow.submit("C-1", srs(2))


def with_gap_version(version):
    first = srs(version)
    return dataclasses.replace(first, gaps=(dataclasses.replace(
        first.gaps[0], test="A guest with ten orders sees two points added to the card."),))


def test_internal_rejections_stop_at_three_and_go_to_the_owner(world):
    for round_number in (1, 2, 3):
        number, _ = to_internal(world, round_number)
        session = world.login("approver")
        shown = world.queue.view(session, number)
        world.queue.decide(session, number, shown["content_hash"], False, "needs more detail")
        state = world.flow.record_internal("C-1", False, "needs more detail")
        assert state == ("drafting" if round_number < 3 else "needs_owner")
    with pytest.raises(Denied):
        world.flow.submit("C-1", srs(4))                  # no more rounds without the Owner
    with pytest.raises(Denied):
        world.flow.owner_decide(world.login("approver"), "C-1", True, "again")
    assert world.flow.owner_decide(world.login("owner_a"), "C-1", True, "one more") == "drafting"
    assert world.flow.status("C-1")["internal"] == 0
    world.flow.submit("C-1", srs(4))


def test_client_changes_stop_at_three_rounds(world):
    states = []
    for version in (1, 2, 3):
        number, _ = to_internal(world, version)
        approve(world, number)
        world.flow.record_internal("C-1", True)
        states.append(world.flow.record_client("C-1", False, "change"))
    assert states == ["drafting", "drafting", "needs_owner"]


def test_qa_problems_loop_back_and_stop_at_three(world):
    problem = [Problem("R3", "untestable", "no clear test", "code")]
    states = []
    for version in (1, 2, 3):
        number, _ = to_internal(world, version)
        approve(world, number)
        world.flow.record_internal("C-1", True)
        world.flow.record_client("C-1", True)
        states.append(world.flow.record_qa("C-1", problem))
    assert states == ["drafting", "drafting", "needs_owner"]
    assert "R3: no clear test" in world.flow.status("C-1")["note"]


def test_ops_questions_must_be_answered_and_loops_stop(world):
    number, _ = to_internal(world)
    approve(world, number)
    world.flow.record_internal("C-1", True)
    world.flow.record_client("C-1", True)
    world.flow.record_qa("C-1", [])
    world.flow.qa_signoff(world.login("qa_lead"), "C-1")
    ids = world.flow.record_ops("C-1", [ops_review.Question("R3", "client", "Do points expire?",
                                                            True)])
    with pytest.raises(Denied, match="open questions"):
        world.flow.ops_signoff(world.login("ops_lead"), "C-1")
    assert [q[1] for q in world.flow.open_questions("C-1")] == ["client"]
    world.flow.answer_question(ids[0])
    assert world.flow.ops_signoff(world.login("ops_lead"), "C-1") == "ready"


def test_a_stopped_case_cannot_move(world):
    from shared.control import Control
    world.flow.submit("C-1", srs())
    Control(world.flow.db_path).stop_case("C-1", "test")
    with pytest.raises(Denied, match="stopped"):
        world.flow.cse_review(world.login("cse"), "C-1", True)
