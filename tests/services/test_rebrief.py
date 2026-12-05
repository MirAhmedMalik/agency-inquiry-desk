"""Free tests: a second brief version is due only after a reopen, a new confirmation and a first brief."""

import sqlite3

from services.front_desk import rebrief


def make(folder, status="confirmed", first_brief=True):
    folder.mkdir()
    path = folder / "r.db"
    raw = sqlite3.connect(path)
    raw.execute("CREATE TABLE IF NOT EXISTS discovery (case_id TEXT PRIMARY KEY, status TEXT)")
    raw.execute("INSERT INTO discovery VALUES ('C-1', ?)", (status,))
    raw.execute("CREATE TABLE IF NOT EXISTS briefs (case_id TEXT PRIMARY KEY, at TEXT NOT NULL)")
    if first_brief:
        raw.execute("INSERT INTO briefs VALUES ('C-1', 'now')")
    raw.commit()
    raw.close()
    return path


def test_nothing_is_due_without_a_reopen(tmp_path):
    assert rebrief.pending(make(tmp_path / "a")) == []


def test_due_once_after_reopen_and_new_confirmation(tmp_path):
    path = make(tmp_path / "a")
    rebrief.note_reopen(path, "C-1")
    assert rebrief.pending(path) == ["C-1"]
    rebrief.note_sent(path, "C-1", 2, "now")
    rebrief.note_sent(path, "C-1", 2, "again")
    assert rebrief.pending(path) == []


def test_not_due_while_discovery_is_still_asking_or_first_brief_missing(tmp_path):
    asking = make(tmp_path / "a", status="asking")
    rebrief.note_reopen(asking, "C-1")
    assert rebrief.pending(asking) == []
    unsent = make(tmp_path / "b", first_brief=False)
    rebrief.note_reopen(unsent, "C-1")
    assert rebrief.pending(unsent) == []