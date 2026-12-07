"""Free tests: emails on handed-off cases go to the scope queue; other cases are untouched."""

import sqlite3
from types import SimpleNamespace

from services.front_desk import scope_intake as s
from services.front_desk.agents.scope_watcher import Suggestion


def db(tmp_path, state="handed_off"):
    path = tmp_path / "m.db"
    raw = sqlite3.connect(path)
    raw.execute("CREATE TABLE srs_flow (case_id TEXT, state TEXT, version INTEGER)")
    raw.execute("INSERT INTO srs_flow VALUES ('C-1', ?, 1)", (state,))
    raw.commit()
    raw.close()
    return path


def desk(path, fail=False):
    def may(agent, case):
        if fail:
            raise RuntimeError("no AI")

    return SimpleNamespace(intake=SimpleNamespace(db_path=path),
                           coordinator=SimpleNamespace(_may_use_llm=may, small_llm=None),
                           queue=SimpleNamespace(approvals=SimpleNamespace(auth=None)))


class Scope:
    added = []

    def __init__(self, db_path, auth):
        pass

    def add(self, case, text, suggestion):
        Scope.added.append((case, text, suggestion.suggestion))
        return 7


def test_handed_off_state_and_missing_table(tmp_path):
    path = db(tmp_path)
    assert s.handed_off(path, "C-1") and not s.handed_off(path, "C-9")
    empty = tmp_path / "e.db"
    sqlite3.connect(empty).close()
    assert not s.handed_off(empty, "C-1")


def test_a_handed_off_email_is_suggested_and_queued(tmp_path, monkeypatch):
    Scope.added = []
    monkeypatch.setattr(s, "ScopeDesk", Scope)
    monkeypatch.setattr(s, "agreed", lambda p, c: [])
    monkeypatch.setattr(s.scope_watcher, "suggest",
                        lambda *a: Suggestion("change_order", "", "new work"))
    assert s.handle(desk(db(tmp_path)), "C-1", " Also table booking ") == "scope request 7 (change_order)"
    assert Scope.added == [("C-1", "Also table booking", "change_order")]


def test_an_ai_failure_still_queues_it_as_unsure(tmp_path, monkeypatch):
    Scope.added = []
    monkeypatch.setattr(s, "ScopeDesk", Scope)
    monkeypatch.setattr(s, "agreed", lambda p, c: [])
    assert "unsure" in s.handle(desk(db(tmp_path), fail=True), "C-1", "hello")
    assert Scope.added[0][2] == "unsure"


def test_other_cases_are_not_touched(tmp_path):
    other = tmp_path / "o"
    other.mkdir()
    assert s.handle(desk(db(other, "qa")), "C-1", "hello") is None