"""Free tests: the scripted approver exists in test mode only and acts like a person."""

import sqlite3
from types import SimpleNamespace

import pytest

from shared.scripted_approver import ScriptedApprover


class Audit:
    def __init__(self):
        self.rows = []

    def append(self, actor, action, result, case_id=None, details=None):
        self.rows.append((actor, action, result, case_id, details))


class Queue:
    def __init__(self, db_path, fail=False):
        self.db_path, self.fail, self.calls = db_path, fail, []

    def view(self, session, number):
        self.calls.append(("view", session, number))
        return {"content_hash": f"h{number}", "content": "text"}

    def decide(self, session, number, seen, approve, reason=""):
        if self.fail:
            raise ValueError("boom")
        self.calls.append(("decide", session, number, seen, approve, reason))


def world(tmp_path, fail=False):
    path = tmp_path / "a.db"
    raw = sqlite3.connect(path)
    raw.execute("CREATE TABLE IF NOT EXISTS approvals (id INTEGER PRIMARY KEY, action TEXT,"
                " case_id TEXT, status TEXT)")
    raw.executemany("INSERT INTO approvals (id, action, case_id, status) VALUES (?,?,?,?)",
                    [(1, "approve_outgoing", "C-1", "waiting"), (2, "approve_price", "C-1", "waiting"),
                     (3, "approve_outgoing", "C-2", "approved"), (4, "qa_signoff", "C-2", "waiting")])
    raw.commit()
    raw.close()
    rules = {"actions": {"approve_outgoing": {"roles": ["owner", "approver"]},
                         "approve_price": {"roles": ["owner"]},
                         "qa_signoff": {"roles": ["qa_lead"]}}}
    auth = SimpleNamespace(rules=rules, audit=Audit())
    queue = Queue(path, fail)
    logins = {"approver": lambda: "S-approver", "owner": lambda: "S-owner"}
    return auth, queue, logins


def test_it_does_not_exist_outside_test_mode(tmp_path):
    auth, queue, logins = world(tmp_path)
    for env in ("dev", "demo", "", "TEST"):
        with pytest.raises(RuntimeError):
            ScriptedApprover(env, queue, auth, logins)
        with pytest.raises(RuntimeError):
            ScriptedApprover.open(env, tmp_path, auth, queue)


def test_it_views_then_decides_with_the_right_account(tmp_path):
    auth, queue, logins = world(tmp_path)
    result = ScriptedApprover("test", queue, auth, logins).run_once()
    assert result == [(1, "approved"), (2, "approved"), (4, "skipped: no scripted role for this action")]
    assert queue.calls == [("view", "S-approver", 1), ("decide", "S-approver", 1, "h1", True, ""),
                           ("view", "S-owner", 2), ("decide", "S-owner", 2, "h2", True, "")]
    assert [(r[0], r[1], r[2]) for r in auth.audit.rows] == [
        ("staff:scripted_approver", "scripted.decide", "approved"),
        ("staff:scripted_owner", "scripted.decide", "approved")]


def test_a_policy_can_reject_with_a_reason(tmp_path):
    auth, queue, logins = world(tmp_path)
    ScriptedApprover("test", queue, auth, logins,
                     policy=lambda view, action: (False, "attack test")).run_once()
    assert ("decide", "S-approver", 1, "h1", False, "attack test") in queue.calls


def test_a_failure_is_reported_and_the_session_is_replaced(tmp_path):
    auth, queue, _ = world(tmp_path, fail=True)
    count = {"n": 0}

    def login():
        count["n"] += 1
        return "S-approver"

    approver = ScriptedApprover("test", queue, auth, {"approver": login, "owner": login})
    result = approver.run_once()
    assert result[0][1].startswith("not done: ValueError")
    assert auth.audit.rows[0][2] == "error"
    approver.run_once()
    assert count["n"] == 4  # two requests per pass, each failure drops its session