"""Approval requests and one-use tokens.

A token is tied to one action, one case, one item, one version, and the exact
content. A changed document voids every earlier approval of it.
"""

import hashlib
import json
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from shared.auth import Denied
from shared.auth.secrets_tools import fingerprint
from shared.auth.staff import StaffAuth
from shared.control import is_stopped
from shared.database import connect


def content_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Target:
    """Exactly what is being approved."""

    action: str          # a four_eyes action from permissions.toml
    case_id: str | None  # None for changes that belong to no case
    item: str
    version: int
    content_hash: str


class Approvals:
    def __init__(self, auth: StaffAuth):
        self.auth = auth
        self.db_path, self.audit, self.clock = auth.db_path, auth.audit, auth.clock

    def request(self, target: Target, contributors: set[str]) -> int:
        """contributors: everyone who prepared, reviewed, or changed it
        ("staff:<name>" or an agent name). They cannot approve it."""
        rule = self.auth.rules["actions"].get(target.action)
        if not rule or not rule.get("four_eyes") or not contributors:
            raise Denied("not an approval action, or no preparer named")
        with connect(self.db_path) as db:
            versions = db.execute(
                "SELECT id, version, contributors FROM approvals WHERE case_id IS ? AND item = ?",
                (target.case_id, target.item)).fetchall()
            if any(v[1] >= target.version for v in versions):
                raise Denied("the version number must go up")
            # whoever worked on an earlier version still counts
            for _, _, earlier in versions:
                contributors = contributors | set(json.loads(earlier))
            db.execute("UPDATE approvals SET status = 'void', token = NULL"
                       " WHERE case_id IS ? AND item = ? AND status IN ('waiting', 'approved')",
                       (target.case_id, target.item))
            number = db.execute(
                "INSERT INTO approvals (action, case_id, item, version, content_hash,"
                " contributors, status) VALUES (?,?,?,?,?,?, 'waiting')",
                (target.action, target.case_id, target.item, target.version,
                 target.content_hash, json.dumps(sorted(contributors)))).lastrowid
        self.audit.append("system", "approval.request", "waiting", case_id=target.case_id,
                          details={"item": target.item, "version": target.version})
        return number

    def decide(self, session: str, number: int, seen_hash: str, approve: bool,
               reason: str = "") -> str | None:
        """Approve (returns the one-use token) or reject. seen_hash is the
        fingerprint of the content the approver was actually shown."""
        with connect(self.db_path) as db:
            row = db.execute("SELECT action, case_id FROM approvals WHERE id = ?",
                             (number,)).fetchone()
        if row is None:
            raise Denied("no such request")
        action, case_id = row
        who = self.auth.require(session, action, case_id)
        name = f"staff:{who.name}"
        token, expires, problem = None, None, None
        with connect(self.db_path) as db:
            status, current_hash, contributors = db.execute(
                "SELECT status, content_hash, contributors FROM approvals WHERE id = ?",
                (number,)).fetchone()
            if status != "waiting":
                problem = "this request is no longer waiting"
            elif name in json.loads(contributors):
                problem = "four-eyes: you worked on this, so someone else must approve"
            elif seen_hash != current_hash:
                problem = "the content shown is not the content waiting for approval"
            else:
                if approve:
                    token = secrets.token_urlsafe(32)
                    minutes = self.auth.rules["approvals"]["token_minutes"]
                    expires = (self.clock.now() + timedelta(minutes=minutes)).isoformat()
                db.execute("UPDATE approvals SET status = ?, token = ?, expires = ?,"
                           " approver = ? WHERE id = ?",
                           ("approved" if approve else "rejected",
                            fingerprint(token) if token else None, expires, name, number))
        result = "denied" if problem else ("approved" if approve else "rejected")
        self.audit.append(name, "approval.decide", result, case_id=case_id,
                          details={"request": number, "reason": problem or reason})
        if problem:
            raise Denied(problem)
        return token

    def consume(self, token: str, target: Target, used_by: str) -> None:
        """Use the token for exactly this target, or raise Denied. Works once."""
        problem = None
        with connect(self.db_path) as db:
            row = db.execute(
                "SELECT id, action, case_id, item, version, content_hash, status, expires"
                " FROM approvals WHERE token = ?", (fingerprint(token),)).fetchone()
            if is_stopped(db, target.case_id):
                problem = "stopped"
            elif row is None:
                problem = "unknown or void token"
            elif row[6] != "approved":
                problem = "token already used or void"
            elif Target(*row[1:6]) != target:
                problem = "token is for a different action, case, version, or content"
            elif self.clock.now() >= datetime.fromisoformat(row[7]):
                problem = "token expired"
            else:
                db.execute("UPDATE approvals SET status = 'used' WHERE id = ?", (row[0],))
        self.audit.append(used_by, "approval.use_token", "deny" if problem else "allow",
                          case_id=target.case_id,
                          details={"for": target.action,
                                   **({"reason": problem} if problem else {})})
        if problem:
            raise Denied(problem)
