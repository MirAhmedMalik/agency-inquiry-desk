from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet
from starlette.testclient import TestClient

from services.dashboard.app import build_app, csrf_for
from shared.approval_queue import ApprovalQueue
from shared.audit import AuditLog
from shared.auth import rules
from shared.auth.approvals import Approvals
from shared.auth.secrets_tools import totp_code
from shared.auth.staff import StaffAuth, create_encryption_key
from shared.clock import FakeClock
from shared.control import Control
from shared.database import connect, create_database
from shared.management.overview import Overview
from shared.management.panel import Panel

PASSWORD = "fake-test-password-1"  # pragma: allowlist secret


@pytest.fixture
def web(tmp_path):
    create_database(tmp_path / "main.db")
    create_encryption_key(tmp_path / "field.key")
    clock = FakeClock(datetime(2026, 12, 2, 6, 0, tzinfo=timezone.utc))
    audit = AuditLog.create(tmp_path / "audit.db", tmp_path / "audit.key", clock)
    auth = StaffAuth(tmp_path / "main.db", tmp_path / "field.key", audit, clock)
    secrets = {"owner": auth.bootstrap_owner("owner", PASSWORD)}
    with connect(auth.db_path) as db:
        for role in rules()["roles"][1:]:
            secrets[role] = auth._insert(db, role, PASSWORD, [role])
    ctx = SimpleNamespace(
        auth=auth, panel=Panel(auth, tmp_path / "fb.jsonl"), overview=Overview(auth.db_path, audit, clock),
        queue=ApprovalQueue(Approvals(auth), Fernet((tmp_path / "field.key").read_bytes())), audit=audit)
    client = TestClient(build_app(ctx), base_url="http://127.0.0.1:8703", follow_redirects=False)

    def login(name):
        clock.advance(seconds=30)
        code = totp_code(secrets[name], int(clock.now().timestamp()) // 30)
        response = client.post("/login", data={"username": name, "password": PASSWORD, "code": code})
        assert response.status_code == 303
        return client.cookies["session"]

    return SimpleNamespace(client=client, login=login, clock=clock, ctx=ctx, db=auth.db_path)


def post(web, path, token, **data):
    return web.client.post(path, data={"csrf": csrf_for(token), **data})


def test_not_logged_in_sees_only_the_login_form(web):
    page = web.client.get("/")
    assert "Staff login" in page.text and "EMERGENCY" not in page.text


def test_only_localhost_may_connect(web):
    other = TestClient(web.client.app, base_url="http://192.168.1.5:8703")
    assert other.get("/").status_code == 403


def test_bad_login_is_refused(web):
    response = web.client.post("/login", data={"username": "owner", "password": "wrong", "code": "000000"})
    assert response.status_code == 401 and "session" not in web.client.cookies


def test_session_cookie_is_safe(web):
    web.client.post("/login", data={"username": "nobody", "password": "x", "code": "1"})
    token = web.login("owner")
    assert token
    header = web.client.get("/").headers
    assert header["cache-control"] == "no-store" and header["x-frame-options"] == "DENY"


def test_owner_sees_the_dashboard_with_all_sections(web):
    web.login("owner")
    page = web.client.get("/").text
    for part in ("EMERGENCY STOP", "Approval queue", "Agents", "Cost", "Security", "All green"):
        assert part in page


def test_a_change_without_the_csrf_code_is_refused(web):
    token = web.login("owner")
    assert web.client.post("/stop", data={"reason": "x"}).status_code == 403
    assert not Control(web.db).stopped()
    assert post(web, "/stop", token, reason="drill").status_code == 200
    assert Control(web.db).stopped()


def test_emergency_stop_from_the_screen_stops_and_screen_turns_red(web):
    token = web.login("owner")
    page = post(web, "/stop", token, reason="drill").text
    assert "RED" in page and "emergency stop is on" in page


def test_viewer_has_no_buttons_and_cannot_force_them(web):
    token = web.login("viewer")
    page = web.client.get("/").text
    assert "EMERGENCY" not in page and "Pause" not in page
    assert post(web, "/stop", token, reason="x").status_code == 403
    assert post(web, "/mode", token, mode="safe", reason="x").status_code == 403
    assert not Control(web.db).stopped() and Control(web.db).mode() == "normal"


def test_mode_and_pause_from_the_screen(web):
    token = web.login("owner")
    assert "Mode is now safe" in post(web, "/mode", token, mode="safe", reason="drill").text
    post(web, "/pause", token, kind="agent", name="matching", reason="check")
    assert Control(web.db).mode() == "safe"
    assert "paused" in web.client.get("/").text


def test_audit_page_is_for_owner_and_viewer_only(web):
    web.login("cse")
    assert web.client.get("/audit").status_code == 403
    web.login("viewer")
    assert web.client.get("/audit").status_code == 200


def test_pages_escape_what_they_show(web):
    token = web.login("owner")
    with connect(web.db) as db:
        db.execute("INSERT INTO alerts (at, kind, detail) VALUES ('2026-12-02T06:00', 'x', '<script>alert(1)</script>')")
    page = web.client.get("/").text
    assert "<script>alert(1)" not in page and "&lt;script&gt;" in page
    assert token


def test_idle_logout(web):
    web.login("owner")
    web.clock.advance(minutes=20)
    assert "Staff login" in web.client.get("/").text


def test_daily_report_page(web):
    web.login("viewer")
    assert "cases opened" in web.client.get("/report").text
