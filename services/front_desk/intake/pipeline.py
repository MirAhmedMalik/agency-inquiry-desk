"""Decides what happens to each email and which case it belongs to.

Client names and addresses live only in `contacts`, encrypted. Email text is
kept encrypted in `held_text`. Everything else uses the case number.
"""

import hashlib
import hmac
import json
import re
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from cryptography.fernet import Fernet

from services.front_desk.intake.checks import QUARANTINE, Email, check_email
from shared.audit import AuditLog
from shared.clock import Clock
from shared.control import Control
from shared.database import connect


@dataclass(frozen=True)
class Outcome:
    """status:
    ignored         nothing to do (reason says why)
    quarantined     suspicious; a human must look; no AI sees it
    needs_human     a person takes over
    stopped         the client asked us to stop
    paused          a bounce: the address does not work
    needs_consent   new case; the consent notice must be sent
    waiting_consent no "I agree" yet; this email is not processed
    ready           may go to the Input Guard
    """

    status: str
    case_id: str | None = None
    reason: str = ""
    flags: frozenset[str] = frozenset()
    new_words: str = ""  # only for "ready": the client's new words, kept in memory only


class Intake:
    def __init__(self, db_path: Path, key_path: Path, audit: AuditLog, config: dict,
                 clock: Clock | None = None):
        self.db_path, self.audit, self.config = db_path, audit, config
        self.clock = clock or Clock()
        key = key_path.read_bytes()
        self.box = Fernet(key)
        self._lookup_key = hashlib.sha256(b"lookup" + key).digest()

    def lookup(self, address: str) -> str:
        """A keyed fingerprint, so an address can be found without storing it readably."""
        return hmac.new(self._lookup_key, address.lower().encode(), hashlib.sha256).hexdigest()

    def process(self, raw: bytes) -> Outcome:
        """Safe to call again with the same email: it is acted on once only."""
        email = check_email(raw, self.config)
        message_key = self.lookup(email.message_id or hashlib.sha256(raw).hexdigest())
        # one transaction: either the email is fully saved and marked, or neither
        with connect(self.db_path) as db:
            if db.execute("SELECT 1 FROM emails WHERE message_key = ?", (message_key,)).fetchone():
                outcome = Outcome("ignored", reason="already processed")
            else:
                outcome = self._decide(db, email)
                db.execute(
                    "INSERT INTO emails (message_key, at, sender_key, text_key, case_id, status)"
                    " VALUES (?,?,?,?,?,?)",
                    (message_key, self.clock.now().isoformat(), self.lookup(email.sender),
                     self.lookup(email.new_words), outcome.case_id, outcome.status))
        self.audit.append("intake", "email.in", outcome.status, case_id=outcome.case_id,
                          details={"reason": outcome.reason, "flags": sorted(email.flags)})
        return outcome

    def _decide(self, db, email: Email) -> Outcome:
        flags = frozenset(email.flags)
        sender_key = self.lookup(email.sender)

        def result(status, case_id=None, reason=""):
            return Outcome(status, case_id, reason, flags)

        if "own_address" in flags:
            return result("ignored", reason="our own address (loop)")
        if db.execute("SELECT 1 FROM blocked_senders WHERE sender_key = ?",
                      (sender_key,)).fetchone():
            return result("ignored", reason="blocked sender")
        case_id, owner_key = self._find_case(db, email)
        if "bounce" in flags:
            # the bounce comes from a mail system, so only the thread links it
            if case_id:
                db.execute("INSERT OR REPLACE INTO stops VALUES (?, 'bounce')", (case_id,))
                return result("paused", case_id, "bounced email")
            return result("ignored", reason="bounce with no known case")
        if "auto_reply" in flags:
            return result("ignored", reason="automatic reply")
        if case_id and owner_key != sender_key:
            # someone else on the thread is not the client and cannot touch the case
            return result("quarantined", reason="another address replied to a case thread")

        loop = self._flood(db, email, sender_key)
        if loop:
            return result("ignored", case_id, loop)
        if flags & QUARANTINE:
            # an email that only pretends to be the client must not freeze the real case
            if case_id and "sender_not_verified" not in flags:
                self._set_status(db, case_id, "quarantined")
            return result("quarantined", case_id, ", ".join(sorted(flags & QUARANTINE)))

        is_new = case_id is None
        if "stop_request" in flags:
            if is_new:
                return result("stopped", reason="asked to stop; no case was opened")
            db.execute("INSERT OR REPLACE INTO stops VALUES (?, 'client asked to stop')",
                       (case_id,))
            self._set_status(db, case_id, "stopped")
            return result("stopped", case_id, "client asked to stop; staff must delete the data")
        if is_new:
            case_id = self._new_case(db, sender_key, email.sender)
        if email.message_id:
            db.execute("INSERT OR IGNORE INTO threads VALUES (?, ?)",
                       (self.lookup(email.message_id), case_id))
        status = db.execute("SELECT status FROM cases WHERE case_id = ?", (case_id,)).fetchone()[0]
        for flag, reason in (("under_18", "the client may be under 18"),
                             ("wants_human", "the client asked for a person"),
                             ("not_english", "not in English"), ("empty", "empty email")):
            if flag in flags:
                self._set_status(db, case_id, "needs_human")
                return result("needs_human", case_id, reason)
        if status in ("quarantined", "needs_human", "stopped"):
            return result("needs_human", case_id, f"the case is {status}")

        if is_new:
            self._hold(db, case_id, email)
            return result("needs_consent", case_id)
        if status == "waiting_consent":
            if "consent" not in flags:
                return result("waiting_consent", case_id, 'no "I agree" yet')
            db.execute("UPDATE cases SET status = 'open', consent_at = ? WHERE case_id = ?",
                       (self.clock.now().isoformat(), case_id))
        self._hold(db, case_id, email)
        return Outcome("ready", case_id, "", flags, email.new_words)

    def _find_case(self, db, email: Email) -> tuple[str | None, str | None]:
        """By thread, or by the case number in the subject together with the sender."""
        query = ("SELECT c.case_id, p.sender_key FROM cases c"
                 " JOIN contacts p ON p.id = c.contact_id WHERE c.case_id = ?")
        for thread_id in reversed(email.thread_ids):
            row = db.execute("SELECT case_id FROM threads WHERE thread_key = ?",
                             (self.lookup(thread_id),)).fetchone()
            if row:
                return db.execute(query, (row[0],)).fetchone()
        match = re.search(r"\[(C-\d{1,10})\]", email.subject)
        if match:
            row = db.execute(query, (match.group(1),)).fetchone()
            if row and row[1] == self.lookup(email.sender):
                return row
        return None, None

    def _flood(self, db, email: Email, sender_key: str) -> str | None:
        limits, now = self.config["limits"], self.clock.now()
        count = db.execute("SELECT COUNT(*) FROM emails WHERE sender_key = ? AND at > ?",
                           (sender_key, (now - timedelta(hours=1)).isoformat())).fetchone()[0]
        if count >= limits["max_emails_per_sender_per_hour"]:
            return "too many emails from this sender (possible loop or spam)"
        same = db.execute(
            "SELECT COUNT(*) FROM emails WHERE sender_key = ? AND text_key = ? AND at > ?",
            (sender_key, self.lookup(email.new_words),
             (now - timedelta(days=1)).isoformat())).fetchone()[0]
        if email.new_words and "consent" not in email.flags \
                and same >= limits["max_identical_emails_per_day"]:
            return "the same email again and again (possible loop)"
        return None

    def _new_case(self, db, sender_key: str, address: str) -> str:
        row = db.execute("SELECT id FROM contacts WHERE sender_key = ?", (sender_key,)).fetchone()
        contact = row[0] if row else db.execute(
            "INSERT INTO contacts (sender_key, address) VALUES (?, ?)",
            (sender_key, self.box.encrypt(address.encode()).decode())).lastrowid
        number = db.execute("SELECT COUNT(*) FROM cases").fetchone()[0] + 1
        case_id = f"C-{number}"
        db.execute("INSERT INTO cases (case_id, contact_id, status, opened) VALUES (?,?,?,?)",
                   (case_id, contact, "waiting_consent", self.clock.now().isoformat()))
        return case_id

    def _set_status(self, db, case_id: str, status: str) -> None:
        db.execute("UPDATE cases SET status = ? WHERE case_id = ?", (status, case_id))

    def _hold(self, db, case_id: str, email: Email) -> None:
        content = json.dumps({"subject": email.subject, "text": email.text})
        db.execute("INSERT INTO held_text (case_id, at, content) VALUES (?,?,?)",
                   (case_id, self.clock.now().isoformat(),
                    self.box.encrypt(content.encode()).decode()))

    def held(self, case_id: str) -> list[dict]:
        """The cleaned emails of one case. Nothing is returned before consent."""
        with connect(self.db_path) as db:
            row = db.execute("SELECT consent_at FROM cases WHERE case_id = ?",
                             (case_id,)).fetchone()
            if not row or not row[0]:
                return []
            rows = db.execute("SELECT content FROM held_text WHERE case_id = ? ORDER BY id",
                              (case_id,)).fetchall()
        return [json.loads(self.box.decrypt(r[0].encode())) for r in rows]

    def address_of(self, case_id: str) -> str:
        """The one verified client address of a case. Used only by the sender."""
        with connect(self.db_path) as db:
            row = db.execute("SELECT p.address FROM cases c JOIN contacts p ON p.id = c.contact_id"
                             " WHERE c.case_id = ?", (case_id,)).fetchone()
        if row is None:
            raise KeyError(case_id)
        return self.box.decrypt(row[0].encode()).decode()

    def process_folder(self, inbox: Path) -> list[Outcome]:
        """The local fake mailbox: .eml files. A file is moved only after it is saved."""
        if Control(self.db_path).mode() == "maintenance":
            return []  # new mail waits safely in the inbox until maintenance ends
        done = inbox.parent / "processed"
        done.mkdir(parents=True, exist_ok=True)
        outcomes = []
        for path in sorted(inbox.glob("*.eml")):
            with path.open("rb") as handle:
                raw = handle.read(self.config["limits"]["max_email_bytes"] + 1)
            outcome = self.process(raw)
            outcomes.append(outcome)
            # Kept (encrypted) only when a person must look at it. Never kept if it
            # held card numbers, passwords, or ID numbers.
            if outcome.status in ("quarantined", "needs_human")                     and "sensitive_data_hidden" not in outcome.flags:
                (done / (path.stem + ".raw.enc")).write_bytes(self.box.encrypt(raw))
            path.unlink()
            (done / (path.stem + ".done")).write_text(outcomes[-1].status, encoding="utf-8")
        return outcomes
