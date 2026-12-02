from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from shared.audit import AuditLog
from shared.auth import Denied, rules, staff_changes
from shared.auth.agents import AgentAuth
from shared.auth.approvals import Approvals, Target, content_hash
from shared.auth.secrets_tools import totp_code
from shared.auth.staff import StaffAuth, create_encryption_key
from shared.clock import FakeClock
from shared.control import Control, Stopped
from shared.database import connect, create_database

PASSWORD = "fake-test-password-1"  # pragma: allowlist secret


@pytest.fixture
def world(tmp_path):
    create_database(tmp_path / "main.db")
    create_encryption_key(tmp_path / "field.key")
    clock = FakeClock(datetime(2026, 11, 27, 6, 0, tzinfo=timezone.utc))
    audit = AuditLog.create(tmp_path / "audit.db", tmp_path / "audit.key", clock)
    auth = StaffAuth(tmp_path / "main.db", tmp_path / "field.key", audit, clock)
    secrets_by_name = {}

    def code(name):
        return totp_code(secrets_by_name[name], int(clock.now().timestamp()) // 30)

    def login(name):
        clock.advance(seconds=30)  # each phone code works once
        return auth.login(name, PASSWORD, code(name))

    for owner in ("owner_a", "owner_b"):
        secrets_by_name[owner] = auth.bootstrap_owner(owner, PASSWORD)
    # one account per other role, inserted directly to keep the tests short
    with connect(auth.db_path) as db:
        for role in rules()["roles"][1:]:
            secrets_by_name[role] = auth._insert(db, role, PASSWORD, [role])
    approvals = Approvals(auth)
    return SimpleNamespace(clock=clock, audit=audit, auth=auth, approvals=approvals,
                           agents=AgentAuth(approvals, audit), control=Control(auth.db_path),
                           login=login, code=code, secrets=secrets_by_name)


def target(action="approve_outgoing", version=1, text="proposal text", case_id="C-1"):
    return Target(action, case_id, "proposal", version, content_hash(text))


def approved(world, wanted, approver="approver"):
    number = world.approvals.request(wanted, {"proposal_writer"})
    return world.approvals.decide(world.login(approver), number, wanted.content_hash, True)


def test_totp_matches_the_published_standard():
    # RFC 6238 test value at time 59, secret "12345678901234567890"
    assert totp_code("GEZDGNBVGY3TQOJQ" * 2, 1, digits=8) == "94287082"  # pragma: allowlist secret


def test_login_needs_both_steps_and_a_code_works_once(world):
    world.clock.advance(seconds=30)
    for password, code in (("wrong-password", world.code("cse")), (PASSWORD, "000000x")):
        with pytest.raises(Denied):
            world.auth.login("cse", password, code)
    code = world.code("cse")
    world.auth.login("cse", PASSWORD, code)
    with pytest.raises(Denied):
        world.auth.login("cse", PASSWORD, code)
    with pytest.raises(Denied):
        world.auth.login("nobody", PASSWORD, code)


def test_too_many_wrong_tries_lock_the_account(world):
    for _ in range(5):
        with pytest.raises(Denied):
            world.auth.login("cse", "wrong-password", "123456")
    with pytest.raises(Denied):
        world.login("cse")
    world.clock.advance(minutes=15)
    assert world.login("cse")


def test_sessions_time_out(world):
    session = world.login("cse")
    world.clock.advance(minutes=14)
    world.auth.require(session, "review_srs")
    world.clock.advance(minutes=16)
    with pytest.raises(Denied, match="session"):
        world.auth.require(session, "review_srs")


def test_every_role_and_action_matches_the_table(world):
    """Everything not allowed is blocked, for all six roles and all actions."""
    for role in rules()["roles"]:
        session = world.login("owner_a" if role == "owner" else role)
        for action, rule in rules()["actions"].items():
            if role in rule["roles"]:
                world.auth.require(session, action)
            else:
                with pytest.raises(Denied):
                    world.auth.require(session, action)
        with pytest.raises(Denied):
            world.auth.require(session, "send_without_approval")


def test_important_rows_of_the_spec_table():
    actions = rules()["actions"]
    assert actions["emergency_stop"]["roles"] == ["owner"]
    assert actions["approve_srs"]["roles"] == ["approver"]
    assert actions["read_audit"]["roles"] == ["owner", "viewer"]
    assert "viewer" not in actions["see_private_details"]["roles"]
    for allowed in rules()["agents"].values():
        assert not any(a.startswith(("approve", "send", "change")) for a in allowed)


def test_sensitive_actions_need_the_password_again(world):
    session = world.login("owner_a")
    world.clock.advance(minutes=6)
    with pytest.raises(Denied, match="again"):
        world.auth.require(session, "manage_staff")
    world.auth.reenter_password(session, PASSWORD)
    world.auth.require(session, "manage_staff")
    with pytest.raises(Denied):
        world.auth.reenter_password(session, "wrong-password")
    with pytest.raises(Denied, match="session"):
        world.auth.require(session, "view_dashboard")


def test_token_works_once_for_exactly_that_item(world):
    wanted = target()
    token = approved(world, wanted)
    for other in (target("approve_handoff"), target(case_id="C-2"), target(version=2),
                  target(text="changed text")):
        with pytest.raises(Denied, match="different"):
            world.approvals.consume(token, other, "sender")
    world.approvals.consume(token, wanted, "sender")
    with pytest.raises(Denied, match="used"):
        world.approvals.consume(token, wanted, "sender")


def test_token_expires(world):
    token = approved(world, target())
    world.clock.advance(minutes=15)
    with pytest.raises(Denied, match="expired"):
        world.approvals.consume(token, target(), "sender")


def test_changed_document_voids_the_approval(world):
    token = approved(world, target())
    world.approvals.request(target(version=2, text="new"), {"proposal_writer"})
    with pytest.raises(Denied, match="void"):
        world.approvals.consume(token, target(), "sender")


def test_four_eyes_also_covers_earlier_versions(world):
    session = world.login("approver")
    first = world.approvals.request(target(), {"staff:approver"})
    with pytest.raises(Denied, match="four-eyes"):
        world.approvals.decide(session, first, target().content_hash, True)
    second = world.approvals.request(target(version=2), {"proposal_writer"})
    with pytest.raises(Denied, match="four-eyes"):
        world.approvals.decide(session, second, target().content_hash, True)
    assert world.approvals.decide(world.login("owner_a"), second, target().content_hash, True)


def test_wrong_role_or_unseen_content_cannot_approve(world):
    number = world.approvals.request(target(), {"proposal_writer"})
    with pytest.raises(Denied):
        world.approvals.decide(world.login("cse"), number, target().content_hash, True)
    with pytest.raises(Denied, match="shown"):
        world.approvals.decide(world.login("approver"), number, content_hash("old"), True)


def test_staff_change_needs_a_second_owner_and_keeps_one_owner(world):
    first, second = world.login("owner_a"), world.login("owner_b")
    number, wanted = staff_changes.propose(world.approvals, first, "new_cse", ["cse"], 1)
    with pytest.raises(Denied, match="four-eyes"):
        world.approvals.decide(first, number, wanted.content_hash, True)
    token = world.approvals.decide(second, number, wanted.content_hash, True)
    with pytest.raises(Denied, match="not the approved"):
        staff_changes.apply(world.approvals, token, wanted, "new_cse", ["owner"], PASSWORD)
    assert staff_changes.apply(world.approvals, token, wanted, "new_cse", ["cse"], PASSWORD)
    with pytest.raises(Denied, match="two Owners"):
        world.auth.bootstrap_owner("owner_c", PASSWORD)


def test_last_owner_cannot_be_removed(world):
    with connect(world.auth.db_path) as db:
        db.execute("UPDATE staff SET roles = '[\"cse\"]' WHERE username = 'owner_b'")
    wanted = Target("approve_staff_change", None, "staff:owner_a", 1,
                    content_hash(staff_changes.change_text("owner_a", ["viewer"])))
    number = world.approvals.request(wanted, {"system"})
    token = world.approvals.decide(world.login("owner_a"), number, wanted.content_hash, True)
    with pytest.raises(Denied, match="last Owner"):
        staff_changes.apply(world.approvals, token, wanted, "owner_a", ["viewer"])


def test_agents_have_least_access_and_only_their_case(world):
    key = world.agents.issue("matching", "C-1")
    world.agents.require("matching", key, "C-1", "read_catalog")
    for agent, case, action in (("matching", "C-1", "read_prices"),
                                ("matching", "C-2", "read_catalog"),
                                ("estimator", "C-1", "read_prices"),
                                ("matching", "C-1", "approve_outgoing")):
        with pytest.raises(Denied):
            world.agents.require(agent, key, case, action)


def test_handoff_agent_needs_a_token_each_time(world):
    key = world.agents.issue("handoff", "C-1")
    wanted = target("approve_handoff")
    with pytest.raises(Denied, match="token"):
        world.agents.require("handoff", key, "C-1", "start_handoff")
    token = approved(world, wanted)
    world.agents.require("handoff", key, "C-1", "start_handoff", token, wanted)
    with pytest.raises(Denied, match="used"):
        world.agents.require("handoff", key, "C-1", "start_handoff", token, wanted)


def test_emergency_stop_halts_everything_at_once(world):
    key = world.agents.issue("matching", "C-1")
    token = approved(world, target())
    with pytest.raises(Denied):
        world.auth.emergency_stop(world.login("approver"), "no right")
    owner = world.login("owner_a")
    world.auth.emergency_stop(owner, "test")
    with pytest.raises(Stopped):
        world.control.check()
    with pytest.raises(Denied):
        world.agents.require("matching", key, "C-1", "read_catalog")
    with pytest.raises(Denied, match="stopped"):
        world.agents.issue("matching", "C-1")
    with pytest.raises(Denied, match="stopped"):
        world.approvals.consume(token, target(), "sender")
    world.auth.resume(owner)
    with pytest.raises(Denied, match="key"):  # old agent keys stay cancelled
        world.agents.require("matching", key, "C-1", "read_catalog")
    assert world.audit.verify() == []


def test_pausing_one_case_leaves_others_running(world):
    world.auth.pause_case(world.login("approver"), "C-1", "check")
    assert world.control.stopped("C-1") and not world.control.stopped("C-2")


def test_secrets_are_not_stored_readably(world):
    session = world.login("cse")
    raw = world.auth.db_path.read_bytes()
    for secret in (PASSWORD, session, world.secrets["cse"]):
        assert secret.encode() not in raw


def test_emergency_override_skips_only_four_eyes_and_is_reviewed(world):
    owner_a = world.login("owner_a")
    number = world.approvals.request(target(), {"staff:owner_a"})
    shown = target().content_hash
    with pytest.raises(Denied, match="four-eyes"):
        world.approvals.decide(owner_a, number, shown, True)
    with pytest.raises(Denied, match="reason"):                 # needs a reason
        world.approvals.decide(owner_a, number, shown, True, "", override=True)
    with pytest.raises(Denied, match="content shown"):          # content check stays
        world.approvals.decide(owner_a, number, content_hash("x"), True, "urgent", override=True)
    world.clock.advance(minutes=6)
    with pytest.raises(Denied, match="again"):                  # password again
        world.approvals.decide(owner_a, number, shown, True, "urgent", override=True)
    world.auth.reenter_password(owner_a, PASSWORD)
    token = world.approvals.decide(owner_a, number, shown, True, "client waiting", override=True)
    world.approvals.consume(token, target(), "sender")
    assert [r[0] for r in world.approvals.overrides_to_review()] == [number]
    with pytest.raises(Denied, match="someone else"):
        world.approvals.review_override(world.login("owner_a"), number, True, "fine")
    with pytest.raises(Denied):                                 # other roles cannot
        world.approvals.review_override(world.login("approver"), number, True, "fine")
    world.approvals.review_override(world.login("owner_b"), number, False, "not urgent")
    assert world.approvals.overrides_to_review() == []
    log = world.audit.read(viewer="test")
    assert any("EMERGENCY_OVERRIDE" in r["details"] for r in log)
    assert any(r["action"] == "approval.override_review" and r["result"] == "PROBLEM" for r in log)
    # an Owner cannot override into an item that only an Approver may approve
    other = world.approvals.request(target("approve_srs", text="srs", case_id="C-2"), {"staff:owner_a"})
    with pytest.raises(Denied):
        world.approvals.decide(world.login("owner_a"), other, content_hash("srs"), True,
                               "urgent", override=True)
