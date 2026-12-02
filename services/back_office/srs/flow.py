"""The SRS path as a small state machine (spec 5.2 steps 7 to 11 and 5.5).

drafting -> cse_review -> internal_approval -> client_approval -> qa -> ops -> ready

Every version is saved and numbered; nothing is overwritten. Every loop has a limit
from config/srs.toml. At a limit the case goes to the Owner or a human, never round
again. A new version voids all earlier sign-offs, so only the newest can be handed
off. Reviewers are shown which requirements changed.
"""

import json
import sqlite3
from dataclasses import asdict
from pathlib import Path

from services.back_office.agents.qa_reviewer import Problem
from services.back_office.srs.model import Srs, changed_gaps
from shared.approval_queue import ApprovalQueue
from shared.auth import Denied
from shared.auth.staff import StaffAuth
from shared.config import _load
from shared.control import is_stopped
from shared.database import connect

SCHEMA = """
CREATE TABLE IF NOT EXISTS srs_versions (
    case_id TEXT NOT NULL, version INTEGER NOT NULL, hash TEXT NOT NULL, data TEXT NOT NULL,
    changed TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY (case_id, version));
CREATE TABLE IF NOT EXISTS srs_flow (
    case_id TEXT PRIMARY KEY, state TEXT NOT NULL, version INTEGER NOT NULL, hash TEXT NOT NULL,
    internal INTEGER NOT NULL DEFAULT 0, client INTEGER NOT NULL DEFAULT 0,
    qa INTEGER NOT NULL DEFAULT 0, ops INTEGER NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS srs_signoffs (
    case_id TEXT NOT NULL, version INTEGER NOT NULL, hash TEXT NOT NULL, kind TEXT NOT NULL,
    by TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY (case_id, version, kind));
CREATE TABLE IF NOT EXISTS srs_questions (
    id INTEGER PRIMARY KEY, case_id TEXT NOT NULL, version INTEGER NOT NULL, req TEXT NOT NULL,
    to_who TEXT NOT NULL, text TEXT NOT NULL, affects_client INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'open');
"""
LIMIT_FOR = {"internal": "internal_rejections", "client": "client_rounds",
             "qa": "qa_rounds", "ops": "ops_rounds"}


class SrsFlow:
    def __init__(self, db_path: Path, auth: StaffAuth, queue: ApprovalQueue):
        self.db_path, self.auth, self.queue = db_path, auth, queue
        self.audit, self.clock = auth.audit, auth.clock
        self.limits = _load("srs.toml")["loops"]
        db = sqlite3.connect(db_path)
        try:
            db.executescript(SCHEMA)
        finally:
            db.close()

    # ---- reading ----

    def status(self, case_id: str) -> dict:
        with connect(self.db_path) as db:
            row = db.execute("SELECT state, version, hash, internal, client, qa, ops, note"
                             " FROM srs_flow WHERE case_id = ?", (case_id,)).fetchone()
        if row is None:
            return {"state": "none", "version": 0}
        return dict(zip(("state", "version", "hash", "internal", "client", "qa", "ops", "note"),
                        row))

    def load(self, case_id: str, version: int | None = None) -> dict | None:
        version = version or self.status(case_id)["version"]
        with connect(self.db_path) as db:
            row = db.execute(
                "SELECT data, changed FROM srs_versions WHERE case_id = ? AND version = ?",
                (case_id, version)).fetchone()
        return {"srs": json.loads(row[0]), "changed": json.loads(row[1])} if row else None

    # ---- moving through the path ----

    def _move(self, case_id: str, state: str, note: str = "", **counts) -> None:
        sets = ", ".join(f"{k} = {k} + {v}" for k, v in counts.items())
        with connect(self.db_path) as db:
            db.execute(f"UPDATE srs_flow SET state = ?, note = ?{', ' + sets if sets else ''}"
                       " WHERE case_id = ?", (state, note[:300], case_id))
        self.audit.append("srs_flow", "srs.state", state, case_id=case_id, details={"note": note})

    def _expect(self, case_id: str, *states: str) -> dict:
        current = self.status(case_id)
        with connect(self.db_path) as db:
            stopped = is_stopped(db, case_id)
        if stopped or current["state"] not in states:
            raise Denied(f"not possible now (state: {'stopped' if stopped else current['state']})")
        return current

    def _after_loop(self, case_id: str, loop: str, to_state: str, note: str) -> str:
        """One more round, or the Owner when the limit is reached."""
        used = self.status(case_id)[loop] + 1
        if used >= self.limits[LIMIT_FOR[loop]]:
            self._move(case_id, "needs_owner", f"{loop} limit reached: {note}", **{loop: 1})
            return "needs_owner"
        self._move(case_id, to_state, note, **{loop: 1})
        return to_state

    def submit(self, case_id: str, srs: Srs, previous: Srs | None = None) -> list[str]:
        """Save a new version (must be higher). Returns the requirements that changed."""
        current = self.status(case_id)
        if current["state"] not in ("none", "drafting"):
            raise Denied(f"a new version is not expected now (state: {current['state']})")
        if srs.version <= current["version"]:
            raise Denied("the version number must go up")
        changed = changed_gaps(previous, srs)
        with connect(self.db_path) as db:
            db.execute("INSERT INTO srs_versions VALUES (?,?,?,?,?,?)",
                       (case_id, srs.version, srs.fingerprint(), json.dumps(asdict(srs)),
                        json.dumps(changed), self.clock.now().isoformat()))
            db.execute("INSERT INTO srs_flow (case_id, state, version, hash) VALUES (?,?,?,?)"
                       " ON CONFLICT(case_id) DO UPDATE SET state = excluded.state,"
                       " version = excluded.version, hash = excluded.hash",
                       (case_id, "cse_review", srs.version, srs.fingerprint()))
        self.audit.append("srs_flow", "srs.submit", "cse_review", case_id=case_id,
                          details={"version": srs.version, "changed": changed})
        return changed

    def _sign(self, case_id: str, kind: str, name: str) -> None:
        current = self.status(case_id)
        with connect(self.db_path) as db:
            db.execute("INSERT OR REPLACE INTO srs_signoffs VALUES (?,?,?,?,?,?)",
                       (case_id, current["version"], current["hash"], kind, name,
                        self.clock.now().isoformat()))

    def signed(self, case_id: str, kind: str) -> bool:
        """Only a sign-off on the newest version, and the same content, counts."""
        current = self.status(case_id)
        with connect(self.db_path) as db:
            return db.execute("SELECT 1 FROM srs_signoffs WHERE case_id = ? AND version = ?"
                              " AND hash = ? AND kind = ?",
                              (case_id, current["version"], current["hash"], kind)
                              ).fetchone() is not None

    def cse_review(self, session: str, case_id: str, ok: bool, note: str = "") -> str:
        who = self.auth.require(session, "review_srs", case_id)
        self._expect(case_id, "cse_review")
        if not ok:
            return self._after_loop(case_id, "internal", "drafting", f"CSE: {note}")
        self._sign(case_id, "cse", f"staff:{who.name}")
        self._move(case_id, "internal_approval")
        return "internal_approval"

    def request_internal(self, case_id: str, technical_text: str) -> tuple[int, object]:
        """The Approver (and nobody who wrote or reviewed it) approves the SRS."""
        self._expect(case_id, "internal_approval")
        version = self.status(case_id)["version"]
        with connect(self.db_path) as db:
            cse = db.execute("SELECT by FROM srs_signoffs WHERE case_id = ? AND kind = 'cse'"
                             " AND version = ?", (case_id, version)).fetchone()
        info = self.load(case_id)
        reasons = (f"changed requirements: {', '.join(info['changed'])}",) if info["changed"] else ()
        return self.queue.add("approve_srs", case_id, "srs", technical_text,
                              {"srs_writer", cse[0]}, reasons)

    def record_internal(self, case_id: str, approved: bool, reason: str = "") -> str:
        """Called after the Approver decided (the decision itself is in the approvals table)."""
        self._expect(case_id, "internal_approval")
        with connect(self.db_path) as db:
            latest = db.execute("SELECT status FROM approvals WHERE case_id = ? AND item = 'srs'"
                                " ORDER BY version DESC LIMIT 1", (case_id,)).fetchone()
        if approved and (latest is None or latest[0] not in ("approved", "used")):
            raise Denied("the Approver has not approved this version")
        if approved:
            self._sign(case_id, "approver", "approval queue")
            self._move(case_id, "client_approval")
            return "client_approval"
        return self._after_loop(case_id, "internal", "drafting", f"Approver rejected: {reason}")

    def record_client(self, case_id: str, approved: bool, note: str = "") -> str:
        """The client's answer (one code approval of the plain version and the price)."""
        self._expect(case_id, "client_approval")
        if approved:
            self._sign(case_id, "client", "client code")
            self._move(case_id, "qa")
            return "qa"
        return self._after_loop(case_id, "client", "drafting", f"client wants changes: {note}")

    def record_qa(self, case_id: str, problems: list[Problem]) -> str:
        self._expect(case_id, "qa")
        if problems:
            text = "; ".join(f"{p.req}: {p.text}" for p in problems)
            return self._after_loop(case_id, "qa", "drafting", text)
        return "qa_clean"  # a QA Lead must still sign (below)

    def qa_signoff(self, session: str, case_id: str) -> str:
        who = self.auth.require(session, "qa_signoff", case_id)
        self._expect(case_id, "qa")
        self._sign(case_id, "qa", f"staff:{who.name}")
        self._move(case_id, "ops")
        return "ops"

    def record_ops(self, case_id: str, questions: list) -> list[int]:
        """Save Ops questions. Client questions are returned for the Front Desk."""
        self._expect(case_id, "ops")
        version, ids = self.status(case_id)["version"], []
        with connect(self.db_path) as db:
            for q in questions:
                ids.append(db.execute(
                    "INSERT INTO srs_questions (case_id, version, req, to_who, text,"
                    " affects_client) VALUES (?,?,?,?,?,?)",
                    (case_id, version, q.req, q.to, q.text, int(q.affects_client))).lastrowid)
        if questions:
            self._after_loop(case_id, "ops", "ops", f"{len(questions)} open questions")
        return ids

    def answer_question(self, question_id: int) -> None:
        with connect(self.db_path) as db:
            db.execute("UPDATE srs_questions SET status = 'answered' WHERE id = ?", (question_id,))

    def open_questions(self, case_id: str) -> list[tuple]:
        with connect(self.db_path) as db:
            return db.execute("SELECT id, to_who, text, affects_client FROM srs_questions"
                              " WHERE case_id = ? AND status = 'open'", (case_id,)).fetchall()

    def ops_signoff(self, session: str, case_id: str) -> str:
        who = self.auth.require(session, "ops_signoff", case_id)
        self._expect(case_id, "ops")
        if self.open_questions(case_id):
            raise Denied("there are still open questions")
        self._sign(case_id, "ops", f"staff:{who.name}")
        self._move(case_id, "ready")
        return "ready"

    def owner_decide(self, session: str, case_id: str, resume: bool, note: str) -> str:
        """At a loop limit the Owner chooses: one more try (counters reset) or stop."""
        who = self.auth.require(session, "owner_decide", case_id)
        self._expect(case_id, "needs_owner")
        if resume:
            with connect(self.db_path) as db:
                db.execute("UPDATE srs_flow SET internal = 0, client = 0, qa = 0, ops = 0"
                           " WHERE case_id = ?", (case_id,))
            self._move(case_id, "drafting", f"Owner {who.name}: {note}")
            return "drafting"
        self._move(case_id, "closed", f"Owner {who.name}: {note}")
        return "closed"

    def mark_handed_off(self, case_id: str) -> None:
        """The package is locked: later changes are change requests, not new versions."""
        if not self.can_hand_off(case_id):
            raise Denied("the SRS is not ready for handoff")
        self._move(case_id, "handed_off", "package locked")

    def can_hand_off(self, case_id: str) -> bool:
        """True only when the newest version has every sign-off."""
        return (self.status(case_id)["state"] == "ready"
                and all(self.signed(case_id, k)
                        for k in ("cse", "approver", "client", "qa", "ops")))
