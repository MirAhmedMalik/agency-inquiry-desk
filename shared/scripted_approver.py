"""Scripted test approver (spec 26.2). TEST MODE ONLY: it refuses to exist in any other mode.

Two staff accounts of its own, so the audit shows who decided: scripted_approver (role approver)
and scripted_owner (role owner, for actions only an Owner may approve, such as the price).
It works like a person: queue.view first, then queue.decide with the hash it was shown. The queue
parks the token as always. Every decision is also audited as "scripted.decide"."""

import json
import secrets
from pathlib import Path

from shared.auth.secrets_tools import totp_code
from shared.database import connect

NAMES = {"approver": "scripted_approver", "owner": "scripted_owner"}
FILE = "scripted_approver.json"


def _require_test(app_env: str) -> None:
    if app_env != "test":
        raise RuntimeError("the scripted approver exists in test mode only")


def approve_all(view: dict, action: str) -> tuple[bool, str]:
    return True, ""


class ScriptedApprover:
    def __init__(self, app_env: str, queue, auth, logins: dict, policy=approve_all):
        """logins: role -> function that returns a session token."""
        _require_test(app_env)
        self.queue, self.auth, self.logins, self.policy = queue, auth, logins, policy
        self.sessions: dict[str, str] = {}

    @classmethod
    def open(cls, app_env: str, folder, auth, queue, policy=approve_all):
        """Creates the two accounts once; their secrets are kept in the test data folder."""
        _require_test(app_env)
        path = Path(folder) / FILE
        creds = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        fresh = {}
        with connect(auth.db_path) as db:
            for role, name in NAMES.items():
                if role not in creds:
                    password = secrets.token_urlsafe(24)
                    fresh[role] = {"password": password,
                                   "secret": auth._insert(db, name, password, [role])}
        if fresh:
            path.write_text(json.dumps({**creds, **fresh}), encoding="utf-8")
            creds = {**creds, **fresh}

        def make(role):
            def login() -> str:
                step = int(auth.clock.now().timestamp()) // 30
                return auth.login(NAMES[role], creds[role]["password"],
                                  totp_code(creds[role]["secret"], step))
            return login

        return cls(app_env, queue, auth, {role: make(role) for role in NAMES}, policy)

    def _session(self, role: str) -> str:
        if role not in self.sessions:
            self.sessions[role] = self.logins[role]()
        return self.sessions[role]

    def run_once(self) -> list[tuple[int, str]]:
        """Decides every waiting request once. Returns (number, what happened)."""
        with connect(self.queue.db_path) as db:
            rows = db.execute("SELECT id, action, case_id FROM approvals WHERE status = 'waiting'"
                              " ORDER BY id").fetchall()
        done = []
        for number, action, case in rows:
            roles = (self.auth.rules["actions"].get(action) or {}).get("roles", [])
            role = "approver" if "approver" in roles else "owner" if "owner" in roles else None
            if role is None or role not in self.logins:
                done.append((number, "skipped: no scripted role for this action"))
                continue
            actor, details = f"staff:{NAMES[role]}", {"request": number, "action": action}
            try:
                session = self._session(role)
                view = self.queue.view(session, number)
                approve, reason = self.policy(view, action)
                self.queue.decide(session, number, view["content_hash"], approve, reason)
                result = "approved" if approve else "rejected"
            except Exception as error:  # the session is dropped; the next pass logs in again
                self.sessions.pop(role, None)
                result = "error"
                details["error"] = f"{type(error).__name__}: {error}"[:200]
            self.auth.audit.append(actor, "scripted.decide", result, case_id=case, details=details)
            done.append((number, result if result != "error" else "not done: " + details["error"]))
        return done