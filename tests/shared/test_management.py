from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from shared.audit import AuditLog
from shared.auth import Denied, rules
from shared.auth.secrets_tools import totp_code
from shared.auth.staff import StaffAuth, create_encryption_key
from shared.clock import FakeClock
from shared.control import Control, Stopped
from shared.database import connect, create_database
from shared.management.overview import Overview
from shared.management.panel import Panel
from shared.management.watchdog import Watchdog

PASSWORD = "fake-test-password-1"  # pragma: allowlist secret
WRONG_PASSWORD = "fake-wrong-password-9"  # pragma: allowlist secret


@pytest.fixture
def world(tmp_path):
    create_database(tmp_path / "main.db")
    create_encryption_key(tmp_path / "field.key")
    clock = FakeClock(datetime(2026, 12, 2, 6, 0, tzinfo=timezone.utc))
    audit = AuditLog.create(tmp_path / "audit.db", tmp_path / "audit.key", clock)
    auth = StaffAuth(tmp_path / "main.db", tmp_path / "field.key", audit, clock)
    secrets = {"owner": auth.bootstrap_owner("owner", PASSWORD)}
    with connect(auth.db_path) as db:
        for role in rules()["roles"][1:]:
            secrets[role] = auth._insert(db, role, PASSWORD, [role])

    def login(name):
        clock.advance(seconds=30)
        return auth.login(name, PASSWORD, totp_code(secrets[name], int(clock.now().timestamp()) // 30))

    panel = Panel(auth, tmp_path / "feedback.jsonl")
    return SimpleNamespace(clock=clock, audit=audit, auth=auth, panel=panel, login=login,
                           control=Control(auth.db_path), db=auth.db_path,
                           overview=Overview(auth.db_path, audit, clock),
                           watchdog=Watchdog(auth.db_path, audit, clock), tmp=tmp_path)


def add_case(world, case_id="C-1", status="open"):
    with connect(world.db) as db:
        db.execute("INSERT OR IGNORE INTO contacts (id, sender_key, address) VALUES (1, 'k', 'x')")
        db.execute("INSERT INTO cases VALUES (?, 1, ?, ?, NULL)",
                   (case_id, status, world.clock.now().isoformat()))


def test_paused_agent_cannot_act_but_others_can(world):
    world.panel.pause(world.login("owner"), "agent", "matching", "testing")
    with pytest.raises(Stopped):
        world.control.check(None, "matching")
    world.control.check(None, "discovery")  # not paused


def test_paused_team_stops_all_its_agents(world):
    world.panel.pause(world.login("approver"), "team", "back_office", "review")
    for agent in ("estimator", "proposal_writer"):
        with pytest.raises(Stopped):
            world.control.check(None, agent)
    world.control.check(None, "input_guard")
    world.panel.unpause(world.login("approver"), "team", "back_office")
    world.control.check(None, "estimator")


def test_only_allowed_roles_use_controls(world):
    with pytest.raises(Denied):
        world.panel.set_mode(world.login("viewer"), "safe", "x")
    with pytest.raises(Denied):
        world.panel.pause(world.login("cse"), "agent", "matching", "x")
    with pytest.raises(Denied):
        world.panel.set_mode(world.login("approver"), "safe", "x")  # owner only


def test_unknown_names_and_modes_are_refused(world):
    token = world.login("owner")
    with pytest.raises(ValueError):
        world.panel.set_mode(token, "party", "x")
    with pytest.raises(ValueError):
        world.panel.pause(token, "agent", "nobody", "x")


def test_modes_are_logged_and_read_fresh(world):
    world.panel.set_mode(world.login("owner"), "safe", "drill")
    assert world.control.mode() == "safe" and not world.control.sends_alone()
    world.panel.set_mode(world.login("owner"), "normal", "done")
    assert world.control.sends_alone()
    assert [r["action"] for r in world.audit.recent("0") if r["action"] == "mode.set"] == ["mode.set"] * 2


def test_take_over_stops_agents_and_restart_resumes_without_duplicates(world):
    add_case(world)
    world.panel.take_over(world.login("approver"), "C-1", "client called")
    with pytest.raises(Stopped):
        world.control.check("C-1")
    world.panel.restart_case(world.login("approver"), "C-1")
    world.control.check("C-1")
    with connect(world.db) as db:
        assert db.execute("SELECT status FROM cases").fetchone()[0] == "open"
        assert db.execute("SELECT COUNT(*) FROM cases").fetchone()[0] == 1


def test_emergency_stop_halts_everything(world):
    world.auth.emergency_stop(world.login("owner"), "drill")
    for agent in ("matching", "discovery"):
        with pytest.raises(Stopped):
            world.control.check(None, agent)
    assert world.overview.health()["ok"] is False
    assert {a["state"] for a in world.overview.agents()} == {"stopped"}


def test_feedback_is_saved_and_hides_personal_details(world):
    world.panel.feedback(world.login("cse"), "matching", "wrong, mail me at a@b.com", "C-1")
    text = (world.tmp / "feedback.jsonl").read_text(encoding="utf-8")
    assert "[email]" in text and "a@b.com" not in text
    with pytest.raises(ValueError):
        world.panel.feedback(world.login("cse"), "matching", "   ")


def test_watchdog_triggers_on_fake_cost_spike_into_safe_mode(world):
    with connect(world.db) as db:
        db.execute("INSERT INTO llm_costs (at, case_id, agent, provider, model, usd)"
                   " VALUES (?, 'C-1', 'matching', 'p', 'm', 0.9)", (world.clock.now().isoformat(),))
    assert "cost" in world.watchdog.run()
    assert world.control.mode() == "safe"
    assert world.watchdog.run() == []  # no flood of the same alert
    world.clock.advance(hours=48)  # it does not resume by itself, even much later
    world.watchdog.run()
    assert world.control.mode() == "safe"


def test_watchdog_triggers_on_errors_and_attacks(world):
    for _ in range(10):
        world.audit.append("matching", "error.llm", "error")
    for _ in range(5):
        world.audit.append("intake", "email.in", "quarantined")
    assert set(world.watchdog.run()) >= {"errors", "attacks"}


def test_watchdog_finds_stuck_cases_and_alert_can_be_acknowledged(world):
    add_case(world)
    world.clock.advance(hours=30)
    world.audit.append("other", "something", "ok")
    assert "stuck" in world.watchdog.run()
    assert world.control.mode() == "normal"  # stuck is an alert, not a stop
    alert = world.overview.alerts()[0]
    world.panel.acknowledge(world.login("owner"), alert["id"])
    assert world.overview.alerts()[0]["seen_by"] == "owner"


def test_quiet_system_raises_nothing(world):
    assert world.watchdog.run() == []
    assert world.overview.health()["ok"] is True


def test_overview_numbers(world):
    add_case(world)
    with connect(world.db) as db:
        db.execute("INSERT INTO approvals (action, case_id, item, version, content_hash, contributors, status)"
                   " VALUES ('approve_outgoing','C-1','proposal',1,'h','[]','waiting')")
    assert world.overview.cases()[0]["case_id"] == "C-1"
    assert world.overview.queue()[0]["item"] == "proposal"
    assert world.overview.cost()["total"] == 0
    report = world.overview.daily_report()
    assert report["cases_opened"] == 1 and report["usd_spent"] == 0
    assert world.overview.health()["queue_size"] == 1


def test_a_changed_audit_log_turns_health_red(world):
    world.audit.append("x", "y", "ok")
    import sqlite3
    db = sqlite3.connect(world.audit.db_path)  # what an attacker with the file could do
    db.executescript("DROP TRIGGER audit_no_update; UPDATE audit SET result = 'changed' WHERE seq = 1;")
    db.close()
    assert not world.overview.health()["ok"]


def test_watchdog_alerts_and_goes_safe_when_the_audit_chain_is_broken(world):
    import sqlite3
    world.audit.append("x", "y", "ok")
    db = sqlite3.connect(world.audit.db_path)
    db.executescript("DROP TRIGGER audit_no_update; UPDATE audit SET result = 'changed' WHERE seq = 1;")
    db.close()
    assert "audit" in world.watchdog.run()
    assert world.control.mode() == "safe"


# ---- client rights (spec 16.3) ----

def rights_world(world):
    from cryptography.fernet import Fernet
    from shared.auth.approvals import Approvals
    box = Fernet((world.tmp / "field.key").read_bytes())
    with connect(world.db) as db:
        db.execute("INSERT INTO contacts (id, sender_key, address) VALUES (1, 'fp', ?)",
                   (box.encrypt(b"client@example.com").decode(),))
        db.execute("INSERT INTO cases VALUES ('C-1', 1, 'open', ?, NULL)", (world.clock.now().isoformat(),))
        db.execute("INSERT INTO held_text (case_id, at, content) VALUES ('C-1', 'now', ?)",
                   (box.encrypt(b"I need a cafe app").decode(),))
        db.execute("INSERT INTO case_facts (case_id, round, at, item, status, value) VALUES"
                   " ('C-1', 1, 'now', 'goal', 'known', ?)", (box.encrypt(b"cafe app").decode(),))
    return Approvals(world.auth), box


def test_staff_can_see_what_is_held_and_it_is_logged(world):
    approvals, box = rights_world(world)
    from shared.management import client_rights
    seen = client_rights.view(approvals, box, world.login("cse"), "C-1")
    assert seen["address"] == "client@example.com" and seen["emails"] == ["I need a cafe app"]
    assert any(r["action"] == "client_data.view" for r in world.audit.recent("0"))
    with pytest.raises(Denied):
        client_rights.view(approvals, box, world.login("viewer"), "C-1")


def test_deletion_needs_a_second_owner_and_removes_personal_details(world):
    approvals, box = rights_world(world)
    from shared.management import client_rights
    with connect(world.db) as db:
        secret_b = world.auth._insert(db, "owner_b", PASSWORD, ["owner"])
    first = world.login("owner")
    number, target = client_rights.propose_erase(approvals, first, "C-1")
    with pytest.raises(Denied):   # the one who asked cannot approve it
        approvals.decide(first, number, target.content_hash, True)
    world.clock.advance(seconds=60)
    second = world.auth.login("owner_b", PASSWORD, totp_code(secret_b, int(world.clock.now().timestamp()) // 30))
    token = approvals.decide(second, number, target.content_hash, True)
    done = client_rights.erase(approvals, token, target, "C-1")
    assert done["held_text"] == 1 and done["case_facts"] == 1
    with connect(world.db) as db:
        assert db.execute("SELECT address FROM contacts").fetchone()[0] == "[deleted]"
        assert db.execute("SELECT COUNT(*) FROM held_text").fetchone()[0] == 0
        assert db.execute("SELECT value FROM case_facts").fetchone()[0] == "[deleted]"
        assert db.execute("SELECT status FROM cases").fetchone()[0] == "erased"
    assert world.audit.verify() == []                      # the chain is still intact
    assert world.control.stopped("C-1")
    with pytest.raises(Denied):                            # a token works once
        client_rights.erase(approvals, token, target, "C-1")



def test_deletion_also_removes_outbox_mails_and_proposal_files(world):
    approvals, box = rights_world(world)
    from pathlib import Path
    from shared.management import client_rights
    base = Path(approvals.db_path).parent
    (base / "mail" / "outbox").mkdir(parents=True, exist_ok=True)
    mine = base / "mail" / "outbox" / "C-1-offer.eml"
    other = base / "mail" / "outbox" / "C-2-offer.eml"
    mine.write_text("x")
    other.write_text("y")
    (base / "proposals" / "C-1").mkdir(parents=True, exist_ok=True)
    pdf = base / "proposals" / "C-1" / "proposal.pdf"
    pdf.write_text("z")
    with connect(world.db) as db:
        secret_b = world.auth._insert(db, "owner_b", PASSWORD, ["owner"])
    first = world.login("owner")
    number, target = client_rights.propose_erase(approvals, first, "C-1")
    world.clock.advance(seconds=60)
    second = world.auth.login("owner_b", PASSWORD, totp_code(secret_b, int(world.clock.now().timestamp()) // 30))
    token = approvals.decide(second, number, target.content_hash, True)
    done = client_rights.erase(approvals, token, target, "C-1")
    assert done["files"] == 2
    assert not mine.exists() and not pdf.exists()
    assert other.exists()                                  # another case's mail is untouched
    assert world.audit.verify() == []


def test_a_rejected_deletion_can_be_asked_again_as_version_2(world):
    approvals, box = rights_world(world)
    from shared.management import client_rights
    with connect(world.db) as db:
        secret_b = world.auth._insert(db, "owner_b", PASSWORD, ["owner"])
    first = world.login("owner")
    number, target = client_rights.propose_erase(approvals, first, "C-1")
    assert target.version == 1
    world.clock.advance(seconds=60)
    second = world.auth.login("owner_b", PASSWORD, totp_code(secret_b, int(world.clock.now().timestamp()) // 30))
    approvals.decide(second, number, target.content_hash, False, "not now")
    number2, target2 = client_rights.propose_erase(approvals, first, "C-1")
    assert number2 != number and target2.version == 2
    token = approvals.decide(second, number2, target2.content_hash, True)
    done = client_rights.erase(approvals, token, target2, "C-1")
    assert done["held_text"] == 1


def test_a_second_deletion_request_is_refused_while_one_is_waiting(world):
    approvals, box = rights_world(world)
    from shared.management import client_rights
    first = world.login("owner")
    client_rights.propose_erase(approvals, first, "C-1")
    with pytest.raises(Denied):
        client_rights.propose_erase(approvals, first, "C-1")


def test_watchdog_ignores_logged_out_page_loads(world):
    for _ in range(8):
        with pytest.raises(Denied):
            world.auth.require("not-a-token", "set_mode")
    assert world.watchdog.run() == []
    assert world.control.mode() == "normal"


def test_watchdog_still_counts_denied_logged_in_staff(world):
    token = world.login("cse")
    for _ in range(6):
        with pytest.raises(Denied):
            world.auth.require(token, "set_mode")
    assert "attacks" in world.watchdog.run()
    assert world.control.mode() == "safe"


def test_watchdog_records_every_switch_to_safe_mode(world):
    with connect(world.db) as db:
        db.execute("INSERT INTO llm_costs (at, case_id, agent, provider, model, usd)"
                   " VALUES (?, 'C-1', 'matching', 'p', 'm', 0.9)", (world.clock.now().isoformat(),))
    world.watchdog.run()
    world.panel.set_mode(world.login("owner"), "normal", "test resume")
    assert world.watchdog.run() == []  # its alert is still open, so no new alert
    assert world.control.mode() == "safe"
    flips = [r for r in world.audit.recent("0") if r["action"] == "mode.set" and r["actor"] == "watchdog"]
    assert len(flips) == 2


# ---- dashboard page for client data (spec 16.3) ----

def two_owners(world):
    with connect(world.db) as db:
        secret_b = world.auth._insert(db, "owner_b", PASSWORD, ["owner"])
    first = world.login("owner")

    def second():
        world.clock.advance(seconds=60)
        return world.auth.login("owner_b", PASSWORD, totp_code(secret_b, int(world.clock.now().timestamp()) // 30))
    return first, second


def test_page_deletion_needs_a_second_owner_and_then_deletes(world):
    from services.dashboard import client_screens
    approvals, box = rights_world(world)
    first, second = two_owners(world)
    message = client_screens.ask_to_erase(world.auth, approvals, first, "C-1", {"password": PASSWORD})
    assert "second Owner" in message
    number, version = client_screens.waiting(world.db, "C-1")
    form = {"number": str(number), "password": PASSWORD}
    with pytest.raises(Denied):   # the one who asked cannot approve
        client_screens.approve_erase(world.auth, approvals, first, "C-1", form, world.db)
    with connect(world.db) as db:
        assert db.execute("SELECT status FROM cases").fetchone()[0] == "open"
    done = client_screens.approve_erase(world.auth, approvals, second(), "C-1", form, world.db)
    assert done.startswith("Deleted.")
    with connect(world.db) as db:
        assert db.execute("SELECT status FROM cases").fetchone()[0] == "erased"
        assert db.execute("SELECT address FROM contacts").fetchone()[0] == "[deleted]"
    assert client_screens.waiting(world.db, "C-1") is None


def test_page_deletion_is_refused_with_a_wrong_password(world):
    from services.dashboard import client_screens
    approvals, box = rights_world(world)
    first = world.login("owner")
    with pytest.raises(Denied):
        client_screens.ask_to_erase(world.auth, approvals, first, "C-1", {"password": WRONG_PASSWORD})
    assert client_screens.waiting(world.db, "C-1") is None


def test_page_approve_without_a_waiting_request_is_refused(world):
    from services.dashboard import client_screens
    approvals, box = rights_world(world)
    first = world.login("owner")
    with pytest.raises(ValueError):
        client_screens.approve_erase(world.auth, approvals, first, "C-1",
                                     {"number": "99", "password": PASSWORD}, world.db)


def test_the_client_data_page_shows_what_is_held_and_the_delete_form(world):
    from starlette.testclient import TestClient
    from services.dashboard.app import build_app
    approvals, box = rights_world(world)
    ctx = SimpleNamespace(auth=world.auth, panel=world.panel, overview=world.overview, audit=world.audit,
                          queue=None, clients=SimpleNamespace(approvals=approvals, box=box, db_path=world.db))
    client = TestClient(build_app(ctx), base_url="http://127.0.0.1")
    client.cookies.set("session", world.login("cse"))
    page = client.get("/client/C-1")
    assert page.status_code == 200 and "client@example.com" in page.text and "Ask to delete" in page.text
    assert "C-1" in client.get("/client").text

def test_page_block_sender_blocks_the_case_sender(world):
    from services.dashboard import client_screens
    rights_world(world)
    with pytest.raises(Denied):   # a CSE may not block senders
        client_screens.block_sender(world.panel, world.login("cse"), "C-1", {"reason": "spam"}, world.db)
    with pytest.raises(ValueError):
        client_screens.block_sender(world.panel, world.login("owner"), "C-1", {"reason": " "}, world.db)
    message = client_screens.block_sender(world.panel, world.login("owner"), "C-1", {"reason": "spam"}, world.db)
    assert "blocked" in message
    with connect(world.db) as db:
        assert db.execute("SELECT reason FROM blocked_senders WHERE sender_key = 'fp'").fetchone()[0] == "spam"
    assert any(r["action"] == "blocklist.add" for r in world.audit.recent("0"))


def test_an_erased_client_cannot_be_blocked(world):
    from services.dashboard import client_screens
    rights_world(world)
    with connect(world.db) as db:
        db.execute("UPDATE contacts SET sender_key = 'erased:C-1'")
    with pytest.raises(ValueError):
        client_screens.block_sender(world.panel, world.login("owner"), "C-1", {"reason": "spam"}, world.db)


def test_the_block_button_shows_only_to_those_who_may_block(world):
    from starlette.testclient import TestClient
    from services.dashboard.app import build_app
    approvals, box = rights_world(world)
    ctx = SimpleNamespace(auth=world.auth, panel=world.panel, overview=world.overview, audit=world.audit,
                          queue=None, clients=SimpleNamespace(approvals=approvals, box=box, db_path=world.db))
    client = TestClient(build_app(ctx), base_url="http://127.0.0.1")
    client.cookies.set("session", world.login("cse"))
    assert "Block this sender" not in client.get("/client/C-1").text
    client.cookies.set("session", world.login("owner"))
    assert "Block this sender" in client.get("/client/C-1").text

# ---- using the audit log (spec 20): search, explain, step through, export ----

def log_world(world):
    world.audit.append("matching", "match", "saved", case_id="C-1", details={"labels": 3})
    world.audit.append("estimator", "llm.call", "provider error", case_id="C-1", details={"usd": 0})
    world.audit.append("input_guard", "email.in", "ready", case_id="C-2", details={"reason": "ok"})
    return world.audit.append("estimator", "llm.call", "ok", case_id="C-1", details={"usd": 0})


def test_log_search_by_agent_event_and_date(world):
    from shared.management import log_tools
    log_world(world)
    rows = world.audit.read(None, viewer="staff:owner")
    assert {r["actor"] for r in log_tools.search(rows, agent="estim")} == {"estimator"}
    assert {r["action"] for r in log_tools.search(rows, event="the AI was asked")} == {"llm.call"}
    assert log_tools.search(rows, start="2026-12-03") == []
    assert len(log_tools.search(rows, start="2026-12-02", end="2026-12-02")) >= 4
    with pytest.raises(ValueError):
        log_tools.search(rows, start="yesterday")


def test_log_explain_shows_the_record_and_what_came_before(world):
    from shared.management import log_tools
    seq = log_world(world)
    info = log_tools.explain(world.audit.read(None, viewer="staff:owner"), seq)
    assert info["row"]["seq"] == seq and info["row"]["case_id"] == "C-1"
    assert info["before"] and all(b["case_id"] == "C-1" and b["seq"] < seq for b in info["before"])
    with pytest.raises(ValueError):
        log_tools.explain(world.audit.read(None, viewer="staff:owner"), 99999)


def test_log_marks_problems_and_exports_valid_json(world):
    import json
    from shared.management import log_tools
    log_world(world)
    rows = [r for r in world.audit.read("C-1", viewer="staff:owner")]
    assert [log_tools.problem(r) for r in rows if r["action"] == "llm.call"] == [True, False]
    assert len(json.loads(log_tools.export_json(rows))) == len(rows)
    assert log_tools.plain("some_new.action") == "some new: action"


def log_client(world, who):
    from starlette.testclient import TestClient
    from services.dashboard.app import build_app
    ctx = SimpleNamespace(auth=world.auth, panel=world.panel, overview=world.overview,
                          audit=world.audit, queue=SimpleNamespace(waiting=lambda: []))
    client = TestClient(build_app(ctx), base_url="http://127.0.0.1")
    client.cookies.set("session", world.login(who))
    return client


def test_log_pages_work_for_the_owner(world):
    seq = log_world(world)
    client = log_client(world, "owner")
    assert "estimator" in client.get("/audit?agent=estimator").text
    assert client.get("/audit?from=yesterday").status_code == 400
    assert "Why (what was logged)" in client.get(f"/audit/row/{seq}").text
    assert client.get("/audit/row/99999").status_code == 404
    page = client.get("/audit/replay/C-1")
    assert page.status_code == 200 and "First problem" in page.text
    export = client.get("/audit/export?case=C-1")
    assert export.status_code == 200 and "attachment" in export.headers["content-disposition"]
    assert export.json()[0]["case_id"] == "C-1"
    assert client.get("/audit/export").status_code == 400


def test_log_pages_are_closed_to_other_roles(world):
    seq = log_world(world)
    client = log_client(world, "cse")
    for path in (f"/audit/row/{seq}", "/audit/replay/C-1", "/audit/export?case=C-1"):
        assert client.get(path).status_code == 403, path


def test_the_viewer_may_use_the_log_pages(world):
    seq = log_world(world)
    client = log_client(world, "viewer")
    assert client.get(f"/audit/row/{seq}").status_code == 200
    assert client.get("/audit/replay/C-1").status_code == 200

def test_an_owner_can_unblock_a_sender_and_it_is_logged(world):
    from services.dashboard import client_screens
    rights_world(world)
    owner = world.login("owner")
    client_screens.block_sender(world.panel, owner, "C-1", {"reason": "spam"}, world.db)
    with pytest.raises(Denied):
        client_screens.unblock_sender(world.panel, world.login("cse"), "C-1", {"reason": "mistake"}, world.db)
    assert client_screens.is_blocked(world.db, "C-1")
    message = client_screens.unblock_sender(world.panel, owner, "C-1", {"reason": "mistake"}, world.db)
    assert "unblocked" in message and not client_screens.is_blocked(world.db, "C-1")
    assert any(r["action"] == "blocklist.remove" for r in world.audit.recent("0"))
    with pytest.raises(ValueError):
        client_screens.unblock_sender(world.panel, owner, "C-1", {"reason": "mistake"}, world.db)


def test_the_page_offers_unblock_for_a_blocked_sender(world):
    from starlette.testclient import TestClient
    from services.dashboard import client_screens
    from services.dashboard.app import build_app
    approvals, box = rights_world(world)
    ctx = SimpleNamespace(auth=world.auth, panel=world.panel, overview=world.overview, audit=world.audit,
                          queue=None, clients=SimpleNamespace(approvals=approvals, box=box, db_path=world.db))
    client = TestClient(build_app(ctx), base_url="http://127.0.0.1")
    owner = world.login("owner")
    client.cookies.set("session", owner)
    client_screens.block_sender(world.panel, owner, "C-1", {"reason": "spam"}, world.db)
    page = client.get("/client/C-1").text
    assert "Unblock this sender" in page and "/client/C-1/block_sender" not in page