"""Follow-up: chases a silent client with fixed-template reminders, then puts the case
On hold. No AI text, so these are the only messages that go without a human, and
only to a client who already had an approved first message.
"""

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from services.front_desk import outbound
from services.front_desk.intake.pipeline import Intake
from services.front_desk.sent_log import SCHEMA, note_sent
from shared import case_state
from shared.clock import in_working_hours
from shared.config import _load, app_config
from shared.control import Control, is_stopped
from shared.database import connect

class FollowUp:
    def __init__(self, intake: Intake, outbox: Path):
        self.intake, self.outbox = intake, outbox
        self.db_path, self.clock = intake.db_path, intake.clock
        self.rules = _load("after_deal.toml")["followup"]
        db = sqlite3.connect(self.db_path)
        try:
            db.executescript(SCHEMA)
        finally:
            db.close()

    def _anchor(self, db, case_id: str):
        """Our last real message, if the client has not answered since."""
        sent = db.execute("SELECT id, at FROM sent_mail WHERE case_id = ? AND kind NOT LIKE"
                          " 'reminder%' ORDER BY id DESC LIMIT 1", (case_id,)).fetchone()
        if sent is None:
            return None
        newer = db.execute("SELECT 1 FROM emails WHERE case_id = ? AND status IN ('ready',"
                           " 'waiting_consent', 'needs_consent') AND at > ?",
                           (case_id, sent[1])).fetchone()
        return None if newer else sent

    def run(self) -> list[tuple[str, str]]:
        """Safe to call as often as you like: every reminder is sent once."""
        now, done = self.clock.now(), []
        if not in_working_hours(now, app_config()["working_hours"]):
            return done
        with connect(self.db_path) as db:
            cases = [r[0] for r in db.execute(
                "SELECT case_id FROM cases WHERE status = 'open'").fetchall()]
        for case_id in cases:
            with connect(self.db_path) as db:
                stopped = is_stopped(db, case_id)
                anchor = None if stopped else self._anchor(db, case_id)
            if anchor is None:
                continue
            days = (now - datetime.fromisoformat(anchor[1])) // timedelta(days=1)
            if days >= self.rules["on_hold_day"]:
                with connect(self.db_path) as db:
                    db.execute("UPDATE cases SET status = 'on_hold' WHERE case_id = ?", (case_id,))
                    db.execute("INSERT INTO alerts (at, kind, detail) VALUES (?,?,?)",
                               (now.isoformat(), "on_hold",
                                f"{case_id}: client silent for {days} days, a human must take over"))
                case_state.mark(self.db_path, case_id, "On hold", f"client silent for {days} days")
                self.intake.audit.append("followup", "case.on_hold", "human told", case_id=case_id,
                                         details={"silent_days": days})
                done.append((case_id, "on_hold"))
                continue
            for day, template in zip(self.rules["reminder_days"], self.rules["templates"]):
                if days >= day and self._send_once(case_id, template, anchor[0]):
                    done.append((case_id, template))
        return done

    def _send_once(self, case_id: str, template: str, anchor: int) -> bool:
        with connect(self.db_path) as db:
            if db.execute("SELECT 1 FROM sent_mail WHERE case_id = ? AND kind = ? AND anchor = ?",
                          (case_id, template, anchor)).fetchone():
                return False
            first_ok = db.execute("SELECT 1 FROM approvals WHERE case_id = ? AND action ="
                                  " 'approve_outgoing' AND status = 'used' LIMIT 1",
                                  (case_id,)).fetchone()
        if not first_ok or template not in self.rules["templates"]:
            return False  # the first message to an address always needs a human
        if not Control(self.db_path).sends_alone():
            return False  # safe or maintenance mode: nothing leaves without a person
        outbound.deliver(self.intake, case_id, outbound.render(template, case_id), self.outbox,
                         f"{case_id}-{template}-{anchor}")
        note_sent(self.db_path, case_id, template, self.clock.now().isoformat(), anchor)
        self.intake.audit.append("followup", "email.reminder", template, case_id=case_id)
        return True
