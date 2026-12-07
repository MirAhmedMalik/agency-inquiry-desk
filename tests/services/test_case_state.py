"""Free tests: the 16 case states, marks with reasons, links, and the silence steps."""

import sqlite3

import pytest

from shared import case_state as cs


def raw(tmp_path, *statements):
    path = tmp_path / "c.db"
    conn = sqlite3.connect(path)
    for statement in statements:
        conn.execute(statement)
    conn.commit()
    conn.close()
    return path


def test_there_are_sixteen_states():
    assert len(cs.STATES) == 16 and len(set(cs.STATES)) == 16
    assert set(cs.MARKED) <= set(cs.STATES)
    assert set(cs.SRS_STATES.values()) <= set(cs.STATES)


def test_derive_walks_the_life_of_a_case():
    assert cs.derive({}) == "New"
    assert cs.derive({"discovery": "asking"}) == "Discovery"
    assert cs.derive({"discovery": "confirmed"}) == "Matching"
    assert cs.derive({"brief": True}) == "Matching"
    assert cs.derive({"brief": True, "offer": True}) == "Proposal"
    assert cs.derive({"offer": True, "offer_sent": True}) == "Waiting for client"
    assert cs.derive({"offer": True, "accepted": True}) == "SRS drafting"
    assert cs.derive({"accepted": True}, "client_approval") == "Approval"
    assert cs.derive({"accepted": True}, "qa") == "QA"
    assert cs.derive({"accepted": True}, "ops") == "Ops review"
    assert cs.derive({"accepted": True}, "ready") == "Ready for handoff"
    assert cs.derive({"accepted": True}, "handed_off") == "Handed off"


def test_a_mark_beats_everything_else():
    assert cs.derive({"accepted": True}, "qa", "On hold") == "On hold"


def test_marks_need_a_reason_and_final_states_stay_final(tmp_path):
    path = raw(tmp_path)
    with pytest.raises(ValueError):
        cs.mark(path, "C-1", "Declined", "  ")
    with pytest.raises(ValueError):
        cs.mark(path, "C-1", "QA", "not a marked state")
    cs.mark(path, "C-1", "Declined", "out of scope")
    assert cs.current_mark(path, "C-1") == "Declined"
    with pytest.raises(ValueError):
        cs.mark(path, "C-1", "Cancelled", "too late")
    assert cs.current_mark(path, "C-2") is None


def test_on_hold_can_be_released_with_a_reason(tmp_path):
    path = raw(tmp_path)
    with pytest.raises(ValueError):
        cs.release(path, "C-1", "back")
    cs.mark(path, "C-1", "On hold", "silent for 14 days")
    assert cs.current_mark(path, "C-1") == "On hold"
    with pytest.raises(ValueError):
        cs.release(path, "C-1", "")
    cs.release(path, "C-1", "client wrote back")
    assert cs.current_mark(path, "C-1") is None
    cs.mark(path, "C-1", "On hold", "silent again")
    assert cs.current_mark(path, "C-1") == "On hold"


def test_links_are_kept_once_and_not_to_itself(tmp_path):
    path = raw(tmp_path)
    cs.link_cases(path, "C-2", "C-1")
    cs.link_cases(path, "C-2", "C-9")
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT old_case_id FROM case_links WHERE case_id = 'C-2'").fetchall() == [("C-1",)]
    with pytest.raises(ValueError):
        cs.link_cases(path, "C-3", "C-3")


def test_front_facts_read_the_tables_and_survive_missing_ones(tmp_path):
    empty = raw(tmp_path)
    assert cs.front_facts(empty, "C-1") == {"discovery": None, "brief": False, "offer": False,
                                            "accepted": False}
    other = tmp_path / "sub"
    other.mkdir()
    path = raw(other,
               "CREATE TABLE IF NOT EXISTS discovery (case_id TEXT PRIMARY KEY, status TEXT)",
               "INSERT INTO discovery VALUES ('C-1', 'confirmed')",
               "CREATE TABLE IF NOT EXISTS briefs (case_id TEXT PRIMARY KEY, at TEXT)",
               "INSERT INTO briefs VALUES ('C-1', 'now')")
    facts = cs.front_facts(path, "C-1")
    assert facts["discovery"] == "confirmed" and facts["brief"] and not facts["offer"]
    assert cs.derive(facts) == "Matching"


def test_back_state_reads_srs_flow(tmp_path):
    assert cs.back_state(raw(tmp_path), "C-1") == "none"
    other = tmp_path / "sub"
    other.mkdir()
    path = raw(other, "CREATE TABLE IF NOT EXISTS srs_flow (case_id TEXT PRIMARY KEY, state TEXT)",
               "INSERT INTO srs_flow VALUES ('C-1', 'ops')")
    assert cs.back_state(path, "C-1") == "ops"
    assert cs.back_state(path, "C-2") == "none"


def test_silence_steps():
    assert [cs.reminder_step(d) for d in (0, 2, 3, 6, 7, 13, 14, 15)] == [
        None, None, "reminder_3", "reminder_3", "reminder_7", "reminder_7", "reminder_7", "on_hold"]