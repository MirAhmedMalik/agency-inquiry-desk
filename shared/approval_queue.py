"""The queue approvers work from: what waits, why, what changed, and who may decide.

Approving goes through here so the approver is shown the content and the
differences, and so approval times are measured. Nothing is ever approved by itself.
"""

import difflib
import json
from datetime import datetime, timedelta

from cryptography.fernet import Fernet

from shared.auth import Denied
from shared.auth.approvals import Approvals, Target, content_hash
from shared.clock import in_working_hours
from shared.config import _load, app_config
from shared.database import connect


def bundle(text: str, attachments: tuple = ()) -> str:
    """The text plus a fingerprint of every attached file: all of it is approved."""
    return text + "".join(f"\n[attached {p.name} {content_hash(p.read_bytes().hex())}]"
                          for p in attachments)


class ApprovalQueue:
    def __init__(self, approvals: Approvals, box: Fernet, config: dict | None = None):
        self.approvals, self.box = approvals, box
        self.db_path, self.audit, self.clock = (approvals.db_path, approvals.audit,
                                                approvals.clock)
        self.rules = config or _load("approvals.toml")["queue"]
        with connect(self.db_path) as db:  # approved tokens waiting for the Front Desk
            db.execute("CREATE TABLE IF NOT EXISTS ready_actions (approval_id INTEGER PRIMARY KEY,"
                       " token TEXT NOT NULL, at TEXT NOT NULL)")  # token is encrypted

    def next_version(self, case_id: str | None, item: str) -> int:
        with connect(self.db_path) as db:
            row = db.execute("SELECT MAX(version) FROM approvals WHERE case_id IS ? AND item = ?",
                             (case_id, item)).fetchone()
        return (row[0] or 0) + 1

    def add(self, action: str, case_id: str | None, item: str, content: str,
            contributors: set[str], reasons: tuple[str, ...] = ()) -> tuple[int, Target]:
        """Queue a new version. Earlier approvals of the same item become void."""
        target = Target(action, case_id, item, self.next_version(case_id, item),
                        content_hash(content))
        number = self.approvals.request(target, contributors)
        sealed = self.box.encrypt(content.encode()).decode()
        with connect(self.db_path) as db:
            db.execute("INSERT INTO drafts VALUES (?,?)", (number, sealed))
            db.execute("INSERT INTO approval_info (approval_id, created, reasons)"
                       " VALUES (?,?,?)",
                       (number, self.clock.now().isoformat(), json.dumps(list(reasons))))
            waiting = db.execute("SELECT COUNT(*) FROM approvals WHERE status = 'waiting'"
                                 ).fetchone()[0]
        if waiting > self.rules["max_waiting"]:
            self.audit.append("system", "approval.queue", "too long", details={"waiting": waiting})
        return number, target

    def content(self, number: int) -> str:
        with connect(self.db_path) as db:
            row = db.execute("SELECT content FROM drafts WHERE approval_id = ?",
                             (number,)).fetchone()
        if row is None:
            raise Denied("no content saved for this request")
        return self.box.decrypt(row[0].encode()).decode()

    def waiting(self) -> list[dict]:
        """Most urgent kind first, then oldest first."""
        with connect(self.db_path) as db:
            rows = db.execute(
                "SELECT a.id, a.action, a.case_id, a.item, a.version, i.created, i.reasons"
                " FROM approvals a JOIN approval_info i ON i.approval_id = a.id"
                " WHERE a.status = 'waiting'").fetchall()
        order = {a: n for n, a in enumerate(self.rules["urgent"])}
        rows.sort(key=lambda r: (order.get(r[1], len(order)), r[5]))
        who = self.approvals.auth.rules["actions"]
        return [{"id": r[0], "action": r[1], "case_id": r[2], "item": r[3], "version": r[4],
                 "age_hours": (self.clock.now() - datetime.fromisoformat(r[5])
                               ).total_seconds() / 3600,
                 "reasons": json.loads(r[6]), "roles": who[r[1]]["roles"]} for r in rows]

    def view(self, session: str, number: int) -> dict:
        """What an approver is shown. Opening it starts the review timer."""
        with connect(self.db_path) as db:
            row = db.execute("SELECT action, case_id, item, version, content_hash FROM approvals"
                             " WHERE id = ?", (number,)).fetchone()
        if row is None:
            raise Denied("no such request")
        action, case_id, item, version, current = row
        self.approvals.auth.require(session, action, case_id)
        content = self.content(number)
        with connect(self.db_path) as db:
            db.execute("UPDATE approval_info SET viewed = COALESCE(viewed, ?)"
                       " WHERE approval_id = ?", (self.clock.now().isoformat(), number))
            earlier = db.execute(
                "SELECT id FROM approvals WHERE case_id IS ? AND item = ? AND version < ?"
                " ORDER BY version DESC LIMIT 1", (case_id, item, version)).fetchone()
            reasons = db.execute("SELECT reasons FROM approval_info WHERE approval_id = ?",
                                 (number,)).fetchone()
        changes = ""
        if earlier:
            changes = "\n".join(difflib.unified_diff(
                self.content(earlier[0]).splitlines(), content.splitlines(),
                "last version", "this version", lineterm=""))
        return {"content": content, "content_hash": current, "changes": changes,
                "reasons": json.loads(reasons[0]) if reasons else []}

    def decide(self, session: str, number: int, seen_hash: str, approve: bool,
               reason: str = "", override: bool = False) -> str | None:
        with connect(self.db_path) as db:
            row = db.execute("SELECT viewed FROM approval_info WHERE approval_id = ?",
                             (number,)).fetchone()
        if row is None or row[0] is None:
            raise Denied("open the request and read it first")
        if not approve and not reason.strip():
            raise Denied("a rejection needs a reason")
        token = self.approvals.decide(session, number, seen_hash, approve, reason, override)
        seconds = (self.clock.now() - datetime.fromisoformat(row[0])).total_seconds()
        with connect(self.db_path) as db:
            done = db.execute("SELECT COUNT(*) FROM approval_info WHERE seconds IS NOT NULL"
                              ).fetchone()[0] + 1
            spot = approve and (seconds < self.rules["fast_seconds"]
                                or done % self.rules["spot_check_every"] == 0)
            db.execute("UPDATE approval_info SET seconds = ?, spot_check = ?"
                       " WHERE approval_id = ?", (seconds, int(spot), number))
            if token:  # parked, encrypted, for the Front Desk to use once (Change Log 4 Dec)
                db.execute("INSERT OR REPLACE INTO ready_actions VALUES (?,?,?)",
                           (number, self.box.encrypt(token.encode()).decode(),
                            self.clock.now().isoformat()))
        return token

    def spot_checks(self) -> list[tuple[int, float]]:
        """Approvals a second person should look over: (request, seconds taken)."""
        with connect(self.db_path) as db:
            return db.execute("SELECT approval_id, seconds FROM approval_info"
                              " WHERE spot_check = 1 ORDER BY approval_id").fetchall()

    def ready(self) -> list[tuple[int, Target, str]]:
        """Approved items waiting to be acted on: (request, target, one-use token)."""
        with connect(self.db_path) as db:
            rows = db.execute(
                "SELECT r.approval_id, r.token, a.action, a.case_id, a.item, a.version,"
                " a.content_hash FROM ready_actions r JOIN approvals a ON a.id = r.approval_id"
                " ORDER BY r.approval_id").fetchall()
        return [(r[0], Target(*r[2:7]), self.box.decrypt(r[1].encode()).decode()) for r in rows]

    def clear(self, number: int) -> None:
        """Forget a parked token once it is used, expired, or void."""
        with connect(self.db_path) as db:
            db.execute("DELETE FROM ready_actions WHERE approval_id = ?", (number,))

    def check_timeouts(self) -> list[tuple[str, int]]:
        """Reminds, then escalates to the Owner, once each. It never approves."""
        now, done = self.clock.now(), []
        if not in_working_hours(now, app_config()["working_hours"]):
            return done
        with connect(self.db_path) as db:
            rows = db.execute(
                "SELECT a.id, i.created, i.reminded, i.escalated FROM approvals a"
                " JOIN approval_info i ON i.approval_id = a.id WHERE a.status = 'waiting'"
            ).fetchall()
            for number, created, reminded, escalated in rows:
                age = now - datetime.fromisoformat(created)
                if age >= timedelta(hours=self.rules["escalate_after_hours"]) and not escalated:
                    kind, column = "escalate_to_owner", "escalated"
                elif age >= timedelta(hours=self.rules["remind_after_hours"]) and not reminded \
                        and not escalated:
                    kind, column = "remind", "reminded"
                else:
                    continue
                db.execute(f"UPDATE approval_info SET {column} = ? WHERE approval_id = ?",
                           (now.isoformat(), number))
                done.append((kind, number))
        for kind, number in done:
            self.audit.append("system", f"approval.{kind}", "notice", details={"request": number})
        return done
