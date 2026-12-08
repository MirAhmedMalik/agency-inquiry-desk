import sqlite3
from datetime import datetime, timedelta, timezone

from shared.audit import AuditLog
from shared.management import retention

NOW = datetime(2027, 3, 1, tzinfo=timezone.utc)


class Tick:
    def __init__(self):
        self.t = NOW

    def now(self):
        return self.t


def world(tmp_path, days_ago):
    db = sqlite3.connect(tmp_path / "main.db")
    db.executescript("CREATE TABLE cases (case_id TEXT PRIMARY KEY, contact_id INTEGER, status TEXT,"
                     " opened TEXT, consent_at TEXT); CREATE TABLE controls (key TEXT PRIMARY KEY, value TEXT);")
    db.commit()
    db.close()
    clock = Tick()
    log = AuditLog.create(tmp_path / "audit.db", tmp_path / "audit.key", clock)
    for d in days_ago:
        clock.t = NOW - timedelta(days=d)
        log.append("system", "x", "ok")
    clock.t = NOW
    return log


def rows(log, sql="SELECT seq, action FROM audit ORDER BY seq"):
    db = sqlite3.connect(log.db_path)
    try:
        return db.execute(sql).fetchall()
    finally:
        db.close()


def test_weekly_cleanup_prunes_audit_older_than_a_year(tmp_path):
    log = world(tmp_path, [500, 400, 10, 5])
    retention.run(tmp_path / "main.db", tmp_path / "mail", log, NOW)
    assert [r[0] for r in rows(log)] == [3, 4, 5]
    assert rows(log)[-1][1] == "audit.prune"
    assert log.verify() == []


def test_dry_run_prunes_nothing(tmp_path):
    log = world(tmp_path, [500, 400, 10])
    retention.run(tmp_path / "main.db", tmp_path / "mail", log, NOW, apply=False)
    assert [r[0] for r in rows(log)] == [1, 2, 3]


def test_recent_audit_is_left_alone(tmp_path):
    log = world(tmp_path, [10, 5])
    retention.run(tmp_path / "main.db", tmp_path / "mail", log, NOW)
    assert [r[1] for r in rows(log)] == ["x", "x"]


def test_broken_chain_is_not_pruned_and_is_reported(tmp_path):
    log = world(tmp_path, [500, 400, 10])
    db = sqlite3.connect(log.db_path)
    db.execute("DROP TRIGGER audit_no_update")
    db.execute("UPDATE audit SET result = 'changed' WHERE seq = 1")
    db.commit()
    db.close()
    retention.run(tmp_path / "main.db", tmp_path / "mail", log, NOW)
    assert [r[0] for r in rows(log)][:3] == [1, 2, 3]
    assert rows(log)[-1][1] == "retention.audit"


def test_run_if_due_prunes_once_a_week(tmp_path):
    log = world(tmp_path, [500, 400, 10])
    assert retention.run_if_due(tmp_path / "main.db", tmp_path / "mail", log, NOW) is not None
    assert retention.run_if_due(tmp_path / "main.db", tmp_path / "mail", log, NOW + timedelta(days=1)) is None
    assert log.verify() == []