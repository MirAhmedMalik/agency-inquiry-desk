"""Staff controls for the dashboard. Every method checks the person's role first
(StaffAuth.require writes the allow or deny to the audit log), then acts, then logs.
Emergency stop, resume and pause-case already live in StaffAuth.
"""

import json
from pathlib import Path

from shared.audit import hide_personal
from shared.auth.staff import StaffAuth
from shared.config import _load
from shared.control import MODES
from shared.database import connect
from shared.settings import ROOT


class Panel:
    def __init__(self, auth: StaffAuth, feedback_file: Path | None = None):
        self.auth, self.audit, self.db_path, self.clock = auth, auth.audit, auth.db_path, auth.clock
        self.teams = _load("management.toml")["teams"]
        self.feedback_file = feedback_file or ROOT / _load("management.toml")["reports"]["feedback_file"]

    def _log(self, who, action: str, result: str, case_id=None, **details) -> None:
        self.audit.append(f"staff:{who.name}", action, result, case_id=case_id, details=details)

    # ---- mode ----

    def set_mode(self, token: str, mode: str, reason: str) -> None:
        """normal, safe (nothing leaves without a person), or maintenance (no new work)."""
        who = self.auth.require(token, "set_mode")
        if mode not in MODES:
            raise ValueError("unknown mode")
        with connect(self.db_path) as db:
            db.execute("INSERT OR REPLACE INTO controls VALUES ('mode', ?)", (mode,))
        self._log(who, "mode.set", mode, reason=reason)

    # ---- pause one agent or a whole team ----

    def _scope(self, kind: str, name: str) -> str:
        known = set(self.teams) if kind == "team" else {a for v in self.teams.values() for a in v}
        if kind not in ("agent", "team") or name not in known:
            raise ValueError("unknown agent or team")
        return f"{kind}:{name}"

    def pause(self, token: str, kind: str, name: str, reason: str) -> None:
        who = self.auth.require(token, "pause_agent")
        scope = self._scope(kind, name)
        with connect(self.db_path) as db:
            db.execute("INSERT OR REPLACE INTO pauses VALUES (?, ?, ?)", (scope, reason, who.name))
        self._log(who, "agent.pause", scope, reason=reason)

    def unpause(self, token: str, kind: str, name: str) -> None:
        who = self.auth.require(token, "pause_agent")
        scope = self._scope(kind, name)
        with connect(self.db_path) as db:
            db.execute("DELETE FROM pauses WHERE scope = ?", (scope,))
        self._log(who, "agent.unpause", scope)

    # ---- cases ----

    def take_over(self, token: str, case_id: str, reason: str) -> None:
        """A person takes the case: every agent stops touching it."""
        who = self.auth.require(token, "takeover_case", case_id)
        with connect(self.db_path) as db:
            db.execute("INSERT OR REPLACE INTO stops VALUES (?, ?)", (case_id, f"manual: {reason}"))
            db.execute("UPDATE cases SET status = 'manual' WHERE case_id = ?", (case_id,))
        self._log(who, "case.takeover", "manual", case_id, reason=reason)

    def restart_case(self, token: str, case_id: str) -> None:
        """Lift a pause so the case carries on from its saved step. Sent messages are
        recorded once (sent_mail, approvals), so nothing is sent or created twice."""
        who = self.auth.require(token, "restart_case", case_id)
        with connect(self.db_path) as db:
            db.execute("DELETE FROM stops WHERE scope = ?", (case_id,))
            db.execute("UPDATE cases SET status = 'open' WHERE case_id = ? AND"
                       " status IN ('manual', 'stopped', 'on_hold')", (case_id,))
        self._log(who, "case.restart", "ok", case_id)

    def block_sender(self, token: str, sender_key: str, reason: str) -> None:
        who = self.auth.require(token, "block_sender")
        with connect(self.db_path) as db:
            db.execute("INSERT OR REPLACE INTO blocked_senders VALUES (?, ?)", (sender_key, reason))
        self._log(who, "blocklist.add", "blocked", reason=reason)

    def unblock_sender(self, token: str, sender_key: str, reason: str) -> None:
        """Undo a block (spec 3.4: block or unblock a sender)."""
        who = self.auth.require(token, "block_sender")
        with connect(self.db_path) as db:
            done = db.execute("DELETE FROM blocked_senders WHERE sender_key = ?", (sender_key,)).rowcount
        if not done:
            raise ValueError("this sender is not blocked")
        self._log(who, "blocklist.remove", "unblocked", reason=reason)

    # ---- alerts and feedback ----

    def acknowledge(self, token: str, alert_id: int) -> None:
        who = self.auth.require(token, "ack_alert")
        with connect(self.db_path) as db:
            db.execute("UPDATE alerts SET seen_by = ? WHERE id = ?", (who.name, alert_id))
        self._log(who, "alert.ack", "ok", alert=alert_id)

    def feedback(self, token: str, agent: str, note: str, case_id: str | None = None) -> None:
        """"This answer was wrong." Saved, and added to the test-case file for review."""
        who = self.auth.require(token, "send_feedback", case_id)
        self._scope("agent", agent)
        note = hide_personal(note.strip()[:1000])
        if not note:
            raise ValueError("write what was wrong")
        at = self.clock.now().isoformat()
        with connect(self.db_path) as db:
            db.execute("INSERT INTO feedback (at, case_id, agent, note, by) VALUES (?,?,?,?,?)",
                       (at, case_id, agent, note, who.name))
        self.feedback_file.parent.mkdir(parents=True, exist_ok=True)
        with self.feedback_file.open("a", encoding="utf-8") as out:
            out.write(json.dumps({"at": at, "case": case_id, "agent": agent, "note": note}) + "\n")
        self._log(who, "feedback.save", "saved", case_id, agent=agent)
