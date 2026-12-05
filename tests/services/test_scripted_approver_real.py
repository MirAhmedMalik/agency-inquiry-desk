"""Free test: the scripted approver works through the REAL queue, auth and audit log."""

from datetime import datetime, timezone

import pytest
from cryptography.fernet import Fernet

from shared.approval_queue import ApprovalQueue
from shared.audit import AuditLog
from shared.auth.approvals import Approvals
from shared.auth.staff import StaffAuth, create_encryption_key
from shared.clock import FakeClock
from shared.database import connect, create_database
from shared.scripted_approver import ScriptedApprover

PASSWORD = "fake-test-password-1"  # pragma: allowlist secret


def build(tmp_path):
    create_database(tmp_path / "main.db")
    create_encryption_key(tmp_path / "field.key")
    clock = FakeClock(datetime(2026, 11, 30, 6, 0, tzinfo=timezone.utc))
    audit = AuditLog.create(tmp_path / "audit.db", tmp_path / "audit.key", clock)
    auth = StaffAuth(tmp_path / "main.db", tmp_path / "field.key", audit, clock)
    auth.bootstrap_owner("owner_a", PASSWORD)
    auth.bootstrap_owner("owner_b", PASSWORD)
    queue = ApprovalQueue(Approvals(auth), Fernet((tmp_path / "field.key").read_bytes()))
    return clock, audit, auth, queue


def test_decides_price_and_offer_and_parks_the_tokens(tmp_path):
    clock, audit, auth, queue = build(tmp_path)
    price_n, _ = queue.add("approve_price", "C-1", "price", "quote text", {"estimator"})
    offer_n, _ = queue.add("approve_outgoing", "C-1", "offer", "offer text", {"proposal_writer"})
    approver = ScriptedApprover.open("test", tmp_path, auth, queue)
    clock.advance(seconds=60)
    result = approver.run_once()
    assert result == [(price_n, "approved"), (offer_n, "approved")]
    assert len(queue.ready()) == 2
    with connect(auth.db_path) as db:
        rows = db.execute("SELECT id, status, approver FROM approvals ORDER BY id").fetchall()
    assert rows == [(price_n, "approved", "staff:scripted_owner"),
                    (offer_n, "approved", "staff:scripted_approver")]
    assert approver.run_once() == []  # nothing is waiting any more
    assert audit.verify() == []


def test_a_second_open_reuses_the_accounts_and_other_modes_refuse(tmp_path):
    clock, audit, auth, queue = build(tmp_path)
    ScriptedApprover.open("test", tmp_path, auth, queue)
    clock.advance(seconds=60)
    ScriptedApprover.open("test", tmp_path, auth, queue)
    with connect(auth.db_path) as db:
        names = [r[0] for r in db.execute("SELECT username FROM staff WHERE username LIKE 'scripted%'")]
    assert sorted(names) == ["scripted_approver", "scripted_owner"]
    for env in ("dev", "demo"):
        with pytest.raises(RuntimeError):
            ScriptedApprover.open(env, tmp_path, auth, queue)