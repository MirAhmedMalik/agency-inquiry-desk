"""Free tests: failed inbox messages are retried safely."""

import asyncio
import json
import sqlite3
from datetime import datetime, timedelta, timezone

from services.back_office.retry import retry_new
from shared.a2a.inbox import SCHEMA
from shared.database import connect

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)


class Audit:
    def __init__(self):
        self.rows = []

    def append(self, *args, **kwargs):
        self.rows.append(args)


class Control:
    def __init__(self, stopped=()):
        self._stopped = set(stopped)

    def stopped(self, case):
        return case in self._stopped


def make(tmp_path, rows):
    path = tmp_path / "inbox.db"
    raw = sqlite3.connect(path)
    raw.executescript(SCHEMA)
    raw.close()
    with connect(path) as db:
        for i, (case, kind, age) in enumerate(rows):
            db.execute("INSERT INTO inbox (id, at, case_id, type, sender, body) VALUES"
                       " (?,?,?,?,?,?)", (f"m{i}", (NOW - timedelta(seconds=age)).isoformat(),
                                          case, kind, "front_desk", json.dumps({"x": 1})))
    return path


def status(path):
    with connect(path) as db:
        return dict(db.execute("SELECT id, status FROM inbox").fetchall())


def run(path, handler, control=None):
    return asyncio.run(retry_new(path, handler, control or Control(), Audit(), now=NOW))


def test_old_failed_brief_is_retried_and_marked_done(tmp_path):
    path, seen = make(tmp_path, [("C1", "new_case_brief", 300)]), []

    async def handler(content):
        seen.append(content["case_id"])

    assert run(path, handler) == [("C1", "retried")]
    assert seen == ["C1"] and status(path) == {"m0": "done"}


def test_young_stopped_and_other_types_are_left_alone(tmp_path):
    path = make(tmp_path, [("C1", "new_case_brief", 5), ("C2", "new_case_brief", 300),
                           ("C3", "srs_ready", 300)])

    async def handler(content):
        raise AssertionError("must not run")

    assert run(path, handler, Control(stopped={"C2"})) == []
    assert set(status(path).values()) == {"new"}


def test_failure_keeps_the_message_new(tmp_path):
    path = make(tmp_path, [("C1", "new_case_brief", 300)])

    async def handler(content):
        raise RuntimeError("no AI")

    assert run(path, handler) == [("C1", "retry failed")]
    assert status(path) == {"m0": "new"}