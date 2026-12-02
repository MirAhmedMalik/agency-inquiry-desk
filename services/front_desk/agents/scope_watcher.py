"""Scope Watcher: compares a later client request with the agreed SRS and SUGGESTS.
A human always makes the decision (included, goodwill, change order, declined)."""

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from shared.auth.staff import StaffAuth
from shared.auth import Denied
from shared.database import connect
from shared.llm import LLMLayer, LLMRequest

CHOICES = ("included", "goodwill", "change_order", "declined")
SCHEMA = """
CREATE TABLE IF NOT EXISTS scope_decisions (
    id INTEGER PRIMARY KEY, case_id TEXT NOT NULL, request TEXT NOT NULL,
    suggestion TEXT NOT NULL, req TEXT NOT NULL, reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'waiting', choice TEXT, why TEXT, by TEXT, at TEXT);
"""


@dataclass(frozen=True)
class Suggestion:
    suggestion: str
    req: str
    reason: str


def suggest(llm: LLMLayer, case_id: str, agreed: list[dict], request_summary: str) -> Suggestion:
    """An unusable answer becomes "unsure", never a guess."""
    data = json.dumps({"agreed": agreed, "new_request": request_summary}, ensure_ascii=False)
    answer = llm.complete(LLMRequest("scope_watcher", "scope_watcher", 1, data,
                                     {"suggestion": str, "req": str, "reason": str},
                                     case_id=case_id, max_output_tokens=4000))
    known = {a["req"] for a in agreed}
    valid = answer["suggestion"] in (*CHOICES, "unsure") and isinstance(answer["reason"], str)
    if not valid or (answer["suggestion"] == "included" and answer["req"] not in known):
        return Suggestion("unsure", "", "the AI answer could not be trusted")
    return Suggestion(answer["suggestion"], answer["req"] if answer["req"] in known else "",
                      answer["reason"][:300])


class ScopeDesk:
    """The queue of requests waiting for a human decision."""

    def __init__(self, db_path: Path, auth: StaffAuth):
        self.db_path, self.auth = db_path, auth
        self.audit, self.clock = auth.audit, auth.clock
        db = sqlite3.connect(db_path)
        try:
            db.executescript(SCHEMA)
        finally:
            db.close()

    def add(self, case_id: str, request_summary: str, s: Suggestion) -> int:
        with connect(self.db_path) as db:
            number = db.execute("INSERT INTO scope_decisions (case_id, request, suggestion,"
                                " req, reason) VALUES (?,?,?,?,?)",
                                (case_id, request_summary[:1500], s.suggestion, s.req,
                                 s.reason)).lastrowid
        self.audit.append("scope_watcher", "scope.suggest", s.suggestion, case_id=case_id,
                          details={"decision": number, "req": s.req})
        return number

    def waiting(self) -> list[tuple]:
        with connect(self.db_path) as db:
            return db.execute("SELECT id, case_id, suggestion, req, reason FROM scope_decisions"
                              " WHERE status = 'waiting' ORDER BY id").fetchall()

    def decide(self, session: str, number: int, choice: str, why: str) -> str:
        """A human chooses. Goodwill and declined need a recorded reason."""
        with connect(self.db_path) as db:
            row = db.execute("SELECT case_id, status FROM scope_decisions WHERE id = ?",
                             (number,)).fetchone()
        if row is None or row[1] != "waiting":
            raise Denied("no such request waiting")
        who = self.auth.require(session, "decide_scope", row[0])
        if choice not in CHOICES:
            raise Denied("choose included, goodwill, change_order, or declined")
        if choice in ("goodwill", "declined") and not why.strip():
            raise Denied("this choice needs a recorded reason")
        with connect(self.db_path) as db:
            db.execute("UPDATE scope_decisions SET status = 'decided', choice = ?, why = ?,"
                       " by = ?, at = ? WHERE id = ?", (choice, why[:300], f"staff:{who.name}",
                                                        self.clock.now().isoformat(), number))
        self.audit.append(f"staff:{who.name}", "scope.decide", choice, case_id=row[0],
                          details={"decision": number, "why": why[:300]})
        return choice
