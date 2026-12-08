import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from shared.audit import AuditLog

BASE = datetime(2026, 1, 1, tzinfo=timezone.utc)


class Tick:
    def __init__(self):
        self.t = BASE

    def now(self):
        return self.t


def make(tmp_path, days):
    clock = Tick()
    log = AuditLog.create(tmp_path / "audit.db", tmp_path / "audit.key", clock)
    for d in days:
        clock.t = BASE + timedelta(days=d)
        log.append("system", "x", "ok")
    return log, clock


def cut(days):
    return BASE + timedelta(days=days)


def seqs(log):
    db = sqlite3.connect(log.db_path)
    try:
        return [r[0] for r in db.execute("SELECT seq FROM audit ORDER BY seq")]
    finally:
        db.close()


def raw(log, sql):
    db = sqlite3.connect(log.db_path)
    try:
        db.execute(sql)
        db.commit()
    finally:
        db.close()


def test_prune_removes_old_records_and_chain_stays_valid(tmp_path):
    log, clock = make(tmp_path, [0, 10, 20, 400, 401])
    assert log.prune(cut(365)) == 3
    assert seqs(log) == [4, 5, 6]  # 6 = the audit.prune record
    assert log.verify() == []
    log.append("system", "y", "ok")
    assert log.verify() == []


def test_changed_anchor_is_caught(tmp_path):
    log, _ = make(tmp_path, [0, 10, 20, 400, 401])
    log.prune(cut(365))
    raw(log, "UPDATE audit_anchor SET hash = '" + "f" * 64 + "'")
    assert log.verify() == ["anchor was changed"]


def test_deleted_anchor_is_caught(tmp_path):
    log, _ = make(tmp_path, [0, 10, 20, 400, 401])
    log.prune(cut(365))
    raw(log, "DELETE FROM audit_anchor")
    assert log.verify() == ["record 1 is missing"]


def test_direct_delete_still_blocked_after_prune(tmp_path):
    log, _ = make(tmp_path, [0, 10, 20, 400, 401])
    log.prune(cut(365))
    with pytest.raises(sqlite3.DatabaseError):
        raw(log, "DELETE FROM audit")
    assert log.verify() == []


def test_all_old_log_keeps_its_last_record(tmp_path):
    log, _ = make(tmp_path, [0, 1, 2])
    assert log.prune(cut(1000)) == 2
    assert seqs(log) == [3, 4]
    assert log.verify() == []


def test_nothing_old_means_nothing_removed(tmp_path):
    log, _ = make(tmp_path, [400, 401])
    assert log.prune(cut(365)) == 0
    assert seqs(log) == [1, 2]
    assert log.verify() == []


def test_prune_refuses_a_broken_chain(tmp_path):
    log, _ = make(tmp_path, [0, 10, 20, 400, 401])
    raw(log, "DROP TRIGGER audit_no_update")
    raw(log, "UPDATE audit SET result = 'changed' WHERE seq = 2")
    with pytest.raises(ValueError):
        log.prune(cut(365))
    assert seqs(log) == [1, 2, 3, 4, 5]


def test_second_prune_moves_the_anchor_forward(tmp_path):
    log, clock = make(tmp_path, [0, 10, 400, 401])
    assert log.prune(cut(365)) == 2
    for d in (800, 801):
        clock.t = cut(d)
        log.append("system", "x", "ok")
    assert log.prune(cut(700)) == 3
    assert seqs(log) == [6, 7, 8]
    assert log.verify() == []