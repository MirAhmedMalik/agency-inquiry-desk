"""Sending an approved offer with a one-time code, and checking the client's reply.

The code proves the person controls the case's email inbox. It does not prove who
they are. It works once, expires, and is tied to one exact version.
"""

import re
import secrets
from datetime import datetime, timedelta
from pathlib import Path

from services.front_desk import outbound
from services.front_desk.intake.pipeline import Intake, Outcome
from shared.approval_queue import ApprovalQueue, bundle
from shared.auth import Denied
from shared.auth.approvals import Target, content_hash
from shared.auth.secrets_tools import fingerprint
from shared.config import _load
from shared.control import is_stopped
from shared.database import connect

# no letters or digits that look alike
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # pragma: allowlist secret (just letters)
CODE = re.compile(rf"\bOK-([{ALPHABET}]{{8}})\b", re.IGNORECASE)
# a short mail that asks for a new code, for example "please send a new code"
NEW_CODE = re.compile(r"\b(new|another|fresh|resend|re-send)\b.{0,25}\bcode\b"
                      r"|\bcode\b.{0,30}\b(expired|not work|did not work|didn't work|"
                      r"doesn't work|no longer work|again)\b", re.IGNORECASE)


class ClientApprovals:
    def __init__(self, queue: ApprovalQueue, intake: Intake, outbox: Path):
        self.queue, self.intake, self.outbox = queue, intake, outbox
        self.approvals = queue.approvals
        self.db_path, self.audit, self.clock = queue.db_path, queue.audit, queue.clock
        self.rules = _load("approvals.toml")["client_code"]

    def send_offer(self, price_token: str, price_target: Target, message_token: str,
                   target: Target, text: str, attachments: tuple[Path, ...]) -> Path:
        """Needs BOTH the Owner's price approval and the message approval."""
        if price_target.action != "approve_price" or price_target.case_id != target.case_id:
            raise Denied("this is not a price approval for this case")
        if content_hash(bundle(text, attachments)) != target.content_hash:
            raise Denied("this is not the approved offer")
        self.approvals.consume(price_token, price_target, "sender")
        # the code is added after approval, in a fixed template sent separately
        path = outbound.send(self.approvals, self.intake, message_token, target, text,
                             self.outbox, attachments)
        self.send_code(target)
        return path

    def send_code(self, target: Target) -> Path:
        """A new code for an offer that was already sent. Older codes stop working."""
        now = self.clock.now()
        code = "".join(secrets.choice(ALPHABET) for _ in range(8))
        with connect(self.db_path) as db:
            self._check_current(db, target.case_id, target.item, target.version,
                                target.content_hash)
            issued = db.execute("SELECT COUNT(*) FROM client_codes WHERE case_id = ? AND item = ?"
                                " AND version = ?",
                                (target.case_id, target.item, target.version)).fetchone()[0]
            if issued >= self.rules["max_codes_per_document"]:
                raise Denied("too many codes for this offer: a human must step in")
            if db.execute("SELECT 1 FROM client_codes WHERE case_id = ? AND status = 'confirmed'"
                          " AND item = ? AND version = ?",
                          (target.case_id, target.item, target.version)).fetchone():
                raise Denied("this offer is already approved")
            db.execute("UPDATE client_codes SET status = 'replaced' WHERE case_id = ?"
                       " AND status = 'open'", (target.case_id,))
            db.execute("INSERT INTO client_codes (case_id, item, version, content_hash,"
                       " fingerprint, expires, wrong, status) VALUES (?,?,?,?,?,?,0,'open')",
                       (target.case_id, target.item, target.version, target.content_hash,
                        fingerprint(f"{target.case_id}:{code}"),
                        (now + timedelta(minutes=self.rules["minutes"])).isoformat()))
            number = db.execute("SELECT last_insert_rowid()").fetchone()[0]
        template = "approval_code_srs" if target.item == "srs_plain" else "approval_code"
        text = outbound.render(template, target.case_id).replace(
            "{code}", f"OK-{code}").replace("{minutes}", str(self.rules["minutes"]))
        path = outbound.deliver(self.intake, target.case_id, text, self.outbox,
                                f"{target.case_id}-code-{number}")
        self.audit.append("sender", "client_code.sent", "fake outbox", case_id=target.case_id,
                          details={"item": target.item, "version": target.version})
        return path

    def _check_current(self, db, case_id, item, version, wanted_hash) -> None:
        """The offer must have been sent, and nothing newer may exist."""
        if is_stopped(db, case_id):
            raise Denied("stopped")
        rows = db.execute("SELECT version, status, content_hash, action FROM approvals"
                          " WHERE case_id = ? AND item = ? ORDER BY version DESC LIMIT 1",
                          (case_id, item)).fetchone()
        if rows != (version, "used", wanted_hash, "approve_outgoing"):
            raise Denied("the offer changed or was never sent, so approval is void")

    def confirm(self, outcome: Outcome, new_words: str) -> str | None:
        """Check a client email that passed intake. Returns None if it holds no
        code, "approved", or the reason it was refused."""
        match = CODE.search(new_words)
        if match is None:
            return self._new_code_request(outcome, new_words)
        # only intake's verified sender of this case ever gets status "ready"
        if outcome.status != "ready" or outcome.case_id is None:
            return "this email may not approve anything"
        case_id, reason, reissue = outcome.case_id, None, None
        with connect(self.db_path) as db:
            row = db.execute("SELECT id, item, version, content_hash, fingerprint, expires,"
                             " wrong FROM client_codes WHERE case_id = ? AND status = 'open'",
                             (case_id,)).fetchone()
            if row is None:
                reason = "there is no open code for this case"
            else:
                number, item, version, wanted, stored, expires, wrong = row
                if self.clock.now() >= datetime.fromisoformat(expires):
                    reason = "the code has expired"
                    reissue = (case_id, item, version, wanted)  # sent after this connection closes
                elif not secrets.compare_digest(
                        stored, fingerprint(f"{case_id}:{match.group(1).upper()}")):
                    wrong += 1
                    status = "locked" if wrong >= self.rules["max_wrong_tries"] else "open"
                    db.execute("UPDATE client_codes SET wrong = ?, status = ? WHERE id = ?",
                               (wrong, status, number))
                    reason = "wrong code"
                else:
                    try:
                        self._check_current(db, case_id, item, version, wanted)
                        db.execute("UPDATE client_codes SET status = 'confirmed',"
                                   " confirmed_at = ? WHERE id = ?",
                                   (self.clock.now().isoformat(), number))
                    except Denied as problem:
                        reason = str(problem)
        if reissue:
            reason += self._reissue(*reissue)
        self.audit.append("client", "client_code.check", "refused" if reason else "approved",
                          case_id=case_id, details={"reason": reason or ""})
        return reason or "approved"

    def _reissue(self, case_id, item, version, wanted_hash) -> str:
        """A client whose code ran out gets a new one, within the cap of codes per document."""
        try:
            self.send_code(Target("approve_outgoing", case_id, item, version, wanted_hash))
        except Denied as problem:
            return f"; no new code sent ({problem})"
        return "; a new code was sent"

    def _new_code_request(self, outcome: Outcome, new_words: str) -> str | None:
        """A short mail that asks for a new code. Returns None if it is not one."""
        if len(new_words) > 200 or not NEW_CODE.search(new_words):
            return None
        if outcome.status != "ready" or outcome.case_id is None:
            return None
        with connect(self.db_path) as db:
            row = db.execute("SELECT item, version, content_hash, status FROM client_codes"
                             " WHERE case_id = ? ORDER BY id DESC LIMIT 1",
                             (outcome.case_id,)).fetchone()
        if row is None or row[3] == "confirmed":
            return None
        if row[3] == "locked":  # a lockout after wrong tries is never undone by a mail
            reason, result = "the code is locked after wrong tries: a human must step in", "refused"
        else:
            note = self._reissue(outcome.case_id, *row[:3])
            reason, result = "new code requested" + note, "refused" if "no new code" in note else "sent"
        self.audit.append("client", "client_code.request", result, case_id=outcome.case_id,
                          details={"reason": reason})
        return reason

    def is_approved(self, case_id: str, item: str) -> bool:
        """True only if the client approved the NEWEST version of this item."""
        with connect(self.db_path) as db:
            return db.execute(
                "SELECT 1 FROM client_codes c WHERE c.case_id = ? AND c.item = ?"
                " AND c.status = 'confirmed' AND c.version = (SELECT MAX(version) FROM approvals"
                " a WHERE a.case_id = c.case_id AND a.item = c.item)",
                (case_id, item)).fetchone() is not None
