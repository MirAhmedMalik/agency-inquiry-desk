"""Each service's queue of accepted messages. Every ID is accepted once only."""

import json
import sqlite3
from pathlib import Path

from shared.a2a.envelope import open_message
from shared.a2a.messages import Rejected
from shared.audit import AuditLog
from shared.clock import Clock
from shared.database import connect

SCHEMA = """
CREATE TABLE IF NOT EXISTS inbox (
    id TEXT PRIMARY KEY,
    at TEXT NOT NULL,
    case_id TEXT NOT NULL,
    type TEXT NOT NULL,
    sender TEXT NOT NULL,
    body TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new'
);
"""


class Inbox:
    def __init__(self, me: str, db_path: Path, public_keys: dict, audit: AuditLog,
                 clock: Clock | None = None):
        self.me, self.db_path, self.public_keys, self.audit = me, db_path, public_keys, audit
        self.clock = clock or Clock()
        db_path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(db_path)
        try:
            db.executescript(SCHEMA)
        finally:
            db.close()

    def receive(self, wire) -> tuple[str, dict | None]:
        """Returns ("accepted", content) or ("duplicate", None). Raises Rejected."""
        try:
            content = open_message(wire, me=self.me, public_keys=self.public_keys,
                                   clock=self.clock)
        except Rejected as reason:
            # Nothing from a rejected message is logged: it cannot be trusted.
            self.audit.append(self.me, "a2a.receive", "rejected", details={"reason": str(reason)})
            raise
        with connect(self.db_path) as db:
            added = db.execute(
                "INSERT OR IGNORE INTO inbox (id, at, case_id, type, sender, body)"
                " VALUES (?,?,?,?,?,?)",
                (content["id"], self.clock.now().isoformat(), content["case_id"],
                 content["type"], content["sender"],
                 json.dumps(content["body"], ensure_ascii=False)),
            ).rowcount
        result = "accepted" if added else "duplicate"
        self.audit.append(self.me, "a2a.receive", result, case_id=content["case_id"],
                          details={"type": content["type"], "from": content["sender"]},
                          versions={"a2a_message": content["version"],
                                    "message_id": content["id"]})
        return result, content if added else None

    def messages(self) -> list[tuple[str, str, str]]:
        """(case, type, status) in arrival order."""
        with connect(self.db_path) as db:
            return db.execute("SELECT case_id, type, status FROM inbox ORDER BY rowid").fetchall()

    def done(self, message_id: str) -> None:
        with connect(self.db_path) as db:
            db.execute("UPDATE inbox SET status = 'done' WHERE id = ?", (message_id,))
