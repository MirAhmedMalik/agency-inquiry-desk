"""A client email on a handed-off case is a possible change, not Discovery. The Scope Watcher
only SUGGESTS; the request lands in the /scope screen and a human decides.
"""

import json
import sqlite3

from services.front_desk.agents import scope_watcher
from services.front_desk.agents.scope_watcher import ScopeDesk, Suggestion
from shared.database import connect


def handed_off(db_path, case: str) -> bool:
    try:
        with connect(db_path) as db:
            row = db.execute("SELECT state FROM srs_flow WHERE case_id = ?", (case,)).fetchone()
    except sqlite3.OperationalError:  # no SRS tables yet
        return False
    return row is not None and row[0] == "handed_off"


def agreed(db_path, case: str) -> list[dict]:
    """What was agreed: [{"req", "text"}], from the newest saved SRS."""
    with connect(db_path) as db:
        row = db.execute("SELECT * FROM srs_versions WHERE case_id = ? ORDER BY version DESC"
                         " LIMIT 1", (case,)).fetchone()
    if row is None:
        return []
    data = json.loads(row[3])
    found = [{"req": r[0], "text": r[1]} for r in data.get("covered", [])]
    found += [{"req": r[0], "text": r[1]} for r in data.get("customizations", [])]
    found += [{"req": g["req"], "text": g["text"]} for g in data.get("gaps", [])]
    return found


def handle(desk, case: str, words: str) -> str | None:
    """None when the case is not handed off (the normal path goes on)."""
    db_path = desk.intake.db_path
    if not handed_off(db_path, case):
        return None
    try:
        desk.coordinator._may_use_llm("scope_watcher", case)
        suggestion = scope_watcher.suggest(desk.coordinator.small_llm, case,
                                           agreed(db_path, case), words[:1500])
    except Exception as error:  # a human still decides
        suggestion = Suggestion("unsure", "", f"the AI check could not run ({type(error).__name__})")
    number = ScopeDesk(db_path, desk.queue.approvals.auth).add(case, words.strip()[:1500],
                                                               suggestion)
    return f"scope request {number} ({suggestion.suggestion})"