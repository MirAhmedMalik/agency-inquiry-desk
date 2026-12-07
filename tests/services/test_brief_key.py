"""Free tests: the newest answered brief version is found, and nothing else is mistaken for one."""

import sqlite3
from types import SimpleNamespace

from services.back_office.brief_key import newest_key


def office(folder, keys):
    folder.mkdir()
    path = folder / "b.db"
    raw = sqlite3.connect(path)
    raw.execute("CREATE TABLE IF NOT EXISTS results (case_id TEXT, kind TEXT, version INTEGER,"
                " at TEXT, data TEXT)")
    for key, kind in keys:
        raw.execute("INSERT INTO results VALUES (?, ?, 1, 'now', '{}')", (key, kind))
    raw.commit()
    raw.close()
    return SimpleNamespace(results=SimpleNamespace(db_path=path))


def test_version_one_when_there_is_only_the_first_answer(tmp_path):
    assert newest_key(office(tmp_path / "a", [("C-1", "reply")]), "C-1") == ("C-1", 1)


def test_the_highest_answered_version_wins(tmp_path):
    keys = [("C-1", "reply"), ("C-1-b2", "reply"), ("C-1-b3", "reply"), ("C-1-b4", "estimate")]
    assert newest_key(office(tmp_path / "a", keys), "C-1") == ("C-1-b3", 3)


def test_other_cases_and_changes_are_not_mistaken_for_briefs(tmp_path):
    keys = [("C-1", "reply"), ("C-1-chg2", "reply"), ("C-10-b2", "reply"), ("C-1-bx", "reply")]
    assert newest_key(office(tmp_path / "a", keys), "C-1") == ("C-1", 1)


def test_no_results_table_or_no_path_falls_back(tmp_path):
    (tmp_path / "e").mkdir()
    empty = SimpleNamespace(results=SimpleNamespace(db_path=tmp_path / "e" / "x.db"))
    assert newest_key(empty, "C-1") == ("C-1", 1)
    assert newest_key(SimpleNamespace(results=SimpleNamespace()), "C-1") == ("C-1", 1)