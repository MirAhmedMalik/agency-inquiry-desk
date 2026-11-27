import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from shared.audit import AuditLog


@pytest.fixture
def log(tmp_path):
    log = AuditLog.create(tmp_path / "audit.db", tmp_path / "audit.key")
    for number in range(1, 4):
        log.append("tester", "step", "ok", case_id="C-1", details={"n": number})
    return log


def tamper(log, sql):
    """What an attacker with the file could do: drop the guards, then edit."""
    db = sqlite3.connect(log.db_path)
    db.executescript("DROP TRIGGER audit_no_update; DROP TRIGGER audit_no_delete;" + sql)
    db.close()


def test_intact_log_passes(log):
    assert log.verify() == []


@pytest.mark.parametrize("sql", ["UPDATE audit SET result = 'x' WHERE seq = 2;",
                                 "DELETE FROM audit WHERE seq = 2;"])
def test_chain_break_is_detected(log, sql):
    tamper(log, sql)
    assert log.verify()


@pytest.mark.parametrize("sql", ["DELETE FROM audit WHERE seq = 3;", "DELETE FROM audit;"])
def test_cutting_the_end_is_detected(log, sql):
    tamper(log, sql)
    assert "removed" in log.verify()[0]


def test_missing_checkpoint_is_detected(log):
    log.checkpoint_path.unlink()
    assert log.verify()


def test_normal_edit_and_delete_are_refused(log):
    db = sqlite3.connect(log.db_path)
    for sql in ("UPDATE audit SET result = 'x'", "DELETE FROM audit"):
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            db.execute(sql)
    db.close()


def test_writers_at_the_same_time_keep_the_chain(log):
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda n: log.append(f"writer-{n % 4}", "step", "ok"), range(40)))
    assert log.verify() == []
    assert len(log.read(viewer="test")) == 44


def test_creating_again_keeps_key_and_records(log, tmp_path):
    again = AuditLog.create(log.db_path, tmp_path / "audit.key")
    again.append("tester", "step", "ok")
    assert again.verify() == []


def test_personal_details_and_secrets_are_hidden(log):
    log.append("tester", "note", "ok", case_id="C-9", details={
        "text": "mail ali@example.com or call +92 300 1234567, password: hunter2",
        "token": "abc",
    })
    saved = log.read("C-9", viewer="staff:test")[0]["details"]
    for private in ("ali@example.com", "1234567", "hunter2", "abc"):
        assert private not in saved


def test_viewing_the_log_is_recorded(log):
    log.read(viewer="staff:test")
    assert log.read(viewer="staff:test")[-2]["action"] == "audit.view"
    assert log.verify() == []
