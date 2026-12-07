"""Free tests: raise_alert writes one row, skips an unseen duplicate, writes again once seen,
and never raises when the database has no alerts table."""

import sqlite3

from shared.alerts import raise_alert
from shared.database import connect, create_database


def rows(path):
    with connect(path) as db:
        return db.execute("SELECT kind, detail, seen_by FROM alerts ORDER BY id").fetchall()


def test_alert_is_written_once_until_it_is_seen(tmp_path):
    path = tmp_path / "main.db"
    create_database(path)
    assert raise_alert(path, "needs_human", "C-1: change 1 has no match") is True
    assert raise_alert(path, "needs_human", "C-1: change 1 has no match") is False
    assert raise_alert(path, "needs_human", "C-2: change 1 has no match") is True
    assert len(rows(path)) == 2
    with connect(path) as db:
        db.execute("UPDATE alerts SET seen_by = 'mir' WHERE detail LIKE 'C-1:%'")
    assert raise_alert(path, "needs_human", "C-1: change 1 has no match") is True
    assert [r[0] for r in rows(path)] == ["needs_human"] * 3


def test_long_detail_is_cut(tmp_path):
    path = tmp_path / "main.db"
    create_database(path)
    raise_alert(path, "needs_human", "x" * 1000)
    assert len(rows(path)[0][1]) == 300


def test_missing_table_does_not_stop_the_caller(tmp_path):
    path = tmp_path / "empty.db"
    sqlite3.connect(path).close()
    assert raise_alert(path, "needs_human", "C-1: something") is False