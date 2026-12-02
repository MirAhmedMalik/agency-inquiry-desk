"""Staff accounts, two-step login, sessions, permissions, and the emergency stop."""

import json
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from cryptography.fernet import Fernet

from shared.audit import AuditLog
from shared.auth import Denied, rules
from shared.auth.secrets_tools import (
    fingerprint, hash_password, matching_totp_step, new_totp_secret, password_matches,
)
from shared.clock import Clock
from shared.database import connect

LOGIN_FAILED = "login failed"  # one message for every reason, so nothing is revealed
_DUMMY_HASH = hash_password(secrets.token_hex(16))


@dataclass(frozen=True)
class Staff:
    name: str
    roles: frozenset[str]


def create_encryption_key(path: Path) -> None:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(Fernet.generate_key())


class StaffAuth:
    def __init__(self, db_path: Path, key_path: Path, audit: AuditLog,
                 clock: Clock | None = None, config: dict | None = None):
        self.db_path, self.audit = db_path, audit
        self.clock = clock or Clock()
        self.rules = config or rules()
        self.limits = self.rules["sessions"]
        self._box = Fernet(key_path.read_bytes())

    # ---- accounts ----

    def bootstrap_owner(self, username: str, password: str) -> str:
        """Create one of the first two Owners (four-eyes needs two). Run by hand
        at setup; refused once two exist. Returns the phone-app secret."""
        with connect(self.db_path) as db:
            if self._owner_count(db) >= 2:
                raise Denied("two Owners already exist; use a staff change request")
            secret = self._insert(db, username, password, ["owner"])
        self.audit.append("setup", "staff.bootstrap_owner", "ok", details={"user": username})
        return secret

    def _insert(self, db, username: str, password: str, roles: list[str]) -> str:
        self._check_roles(roles)
        if len(password) < self.limits["min_password_length"]:
            raise Denied("password too short")
        if not username.isidentifier() or len(username) > 40:
            raise Denied("bad user name")
        if db.execute("SELECT 1 FROM staff WHERE username = ?", (username,)).fetchone():
            raise Denied("user name taken")
        secret = new_totp_secret()
        db.execute("INSERT INTO staff (username, password, totp, roles) VALUES (?,?,?,?)",
                   (username, hash_password(password),
                    self._box.encrypt(secret.encode()).decode(), json.dumps(sorted(roles))))
        return secret

    def _check_roles(self, roles) -> None:
        if not set(roles) <= set(self.rules["roles"]):
            raise Denied("unknown role")

    def _owner_count(self, db) -> int:
        return sum("owner" in json.loads(r[0]) for r in db.execute("SELECT roles FROM staff"))

    # ---- login and sessions ----

    def login(self, username: str, password: str, code: str) -> str:
        now = self.clock.now()
        with connect(self.db_path) as db:
            session = self._try_login(db, username, password, code, now)
        self.audit.append(f"staff:{username[:40]}", "login", "ok" if session else "denied")
        if session is None:
            raise Denied(LOGIN_FAILED)
        return session

    def _try_login(self, db, username, password, code, now) -> str | None:
        row = db.execute("SELECT password, totp, failed, locked_until, last_step FROM staff"
                         " WHERE username = ?", (username,)).fetchone()
        if row is None:
            password_matches(password, _DUMMY_HASH)  # same time as a real account
            return None
        stored, totp, failed, locked_until, last_step = row
        if locked_until and now < datetime.fromisoformat(locked_until):
            return None
        good_password = password_matches(password, stored)
        step = matching_totp_step(self._box.decrypt(totp.encode()).decode(), code, now.timestamp())
        # a phone code works once only
        if not good_password or step is None or step <= last_step:
            failed += 1
            lock = None
            if failed >= self.limits["max_failed_logins"]:
                lock = (now + timedelta(minutes=self.limits["lock_minutes"])).isoformat()
                failed = 0
            db.execute("UPDATE staff SET failed = ?, locked_until = ? WHERE username = ?",
                       (failed, lock, username))
            return None
        db.execute("UPDATE staff SET failed = 0, locked_until = NULL, last_step = ?"
                   " WHERE username = ?", (step, username))
        token = secrets.token_urlsafe(32)
        db.execute("INSERT INTO sessions VALUES (?,?,?,?,?)",
                   (fingerprint(token), username, now.isoformat(), now.isoformat(),
                    now.isoformat()))
        return token

    def _session(self, db, token: str, now) -> tuple[Staff, datetime] | None:
        row = db.execute(
            "SELECT s.username, s.roles, x.created, x.seen, x.password_at FROM sessions x"
            " JOIN staff s ON s.username = x.username WHERE x.token = ?",
            (fingerprint(token),)).fetchone()
        if row is None:
            return None
        name, roles, created, seen, password_at = row
        if (now - datetime.fromisoformat(seen) > timedelta(minutes=self.limits["idle_minutes"])
                or now - datetime.fromisoformat(created) > timedelta(hours=self.limits["max_hours"])):
            db.execute("DELETE FROM sessions WHERE token = ?", (fingerprint(token),))
            return None
        db.execute("UPDATE sessions SET seen = ? WHERE token = ?",
                   (now.isoformat(), fingerprint(token)))
        return Staff(name, frozenset(json.loads(roles))), datetime.fromisoformat(password_at)

    def reenter_password(self, token: str, password: str) -> None:
        now = self.clock.now()
        with connect(self.db_path) as db:
            found = self._session(db, token, now)
            ok = False
            if found:
                stored = db.execute("SELECT password FROM staff WHERE username = ?",
                                    (found[0].name,)).fetchone()[0]
                ok = password_matches(password, stored)
                if ok:
                    db.execute("UPDATE sessions SET password_at = ? WHERE token = ?",
                               (now.isoformat(), fingerprint(token)))
                else:  # guessing here ends the session
                    db.execute("DELETE FROM sessions WHERE token = ?", (fingerprint(token),))
        who = f"staff:{found[0].name}" if found else "unknown"
        self.audit.append(who, "login.reenter_password", "ok" if ok else "denied")
        if not ok:
            raise Denied(LOGIN_FAILED)

    def logout(self, token: str) -> None:
        with connect(self.db_path) as db:
            db.execute("DELETE FROM sessions WHERE token = ?", (fingerprint(token),))

    # ---- permissions ----

    def allowed_actions(self, token: str) -> tuple[Staff, set[str]] | None:
        """Who this session is and what their roles may do, for showing the right
        buttons. Only a display aid: every action is still checked by require()."""
        with connect(self.db_path) as db:
            found = self._session(db, token, self.clock.now())
        if found is None:
            return None
        return found[0], {a for a, r in self.rules["actions"].items() if found[0].roles & set(r["roles"])}

    def require(self, token: str, action: str, case_id: str | None = None) -> Staff:
        """The one permission check for people. Every decision is logged."""
        now = self.clock.now()
        with connect(self.db_path) as db:
            found = self._session(db, token, now)
        reason = None
        rule = self.rules["actions"].get(action)
        if found is None:
            reason = "no valid session"
        elif rule is None or not found[0].roles & set(rule["roles"]):
            reason = "role not allowed"
        elif rule.get("reauth") and now - found[1] > timedelta(minutes=self.limits["reauth_minutes"]):
            reason = "password must be entered again"
        who = f"staff:{found[0].name}" if found else "unknown"
        self.audit.append(who, "permission", "deny" if reason else "allow", case_id=case_id,
                          details={"for": action, **({"reason": reason} if reason else {})})
        if reason:
            raise Denied(reason)
        return found[0]

    # ---- emergency stop ----

    def emergency_stop(self, token: str, reason: str) -> None:
        """Stops everything and cancels every agent key, in one transaction."""
        who = self.require(token, "emergency_stop")
        with connect(self.db_path) as db:
            db.execute("INSERT OR REPLACE INTO stops VALUES ('system', ?)", (reason,))
            cancelled = db.execute("DELETE FROM agent_keys").rowcount
        self.audit.append(f"staff:{who.name}", "emergency_stop", "stopped",
                          details={"reason": reason, "agent_keys_cancelled": cancelled})

    def resume(self, token: str, case_id: str | None = None) -> None:
        """Lift the stop. Agent keys stay cancelled until new ones are issued."""
        who = self.require(token, "resume_system", case_id)
        with connect(self.db_path) as db:
            db.execute("DELETE FROM stops WHERE scope = ?", (case_id or "system",))
        self.audit.append(f"staff:{who.name}", "resume", "ok", case_id=case_id)

    def pause_case(self, token: str, case_id: str, reason: str) -> None:
        who = self.require(token, "pause_case", case_id)
        with connect(self.db_path) as db:
            db.execute("INSERT OR REPLACE INTO stops VALUES (?, ?)", (case_id, reason))
        self.audit.append(f"staff:{who.name}", "pause_case", "paused", case_id=case_id,
                          details={"reason": reason})
