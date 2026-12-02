"""After the deal: change requests, the learning step, and overrun alerts (spec 10.6).

All numbers are plain code. Humans enter hours and decide; nothing changes a price,
a rate, or the past-project data by itself.
"""

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from statistics import mean

from services.front_desk.client_approval import ClientApprovals
from shared.auth import Denied
from shared.auth.staff import StaffAuth
from shared.catalog import Catalog
from shared.config import _load
from shared.database import connect
from shared import pricing
from shared.pricing import Item, Quote

SCHEMA = """
CREATE TABLE IF NOT EXISTS change_requests (
    id INTEGER PRIMARY KEY, case_id TEXT NOT NULL, text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open', item TEXT, decision INTEGER);
CREATE TABLE IF NOT EXISTS actuals (
    id INTEGER PRIMARY KEY, case_id TEXT NOT NULL, req TEXT NOT NULL, estimated REAL NOT NULL,
    real REAL NOT NULL, outcome TEXT NOT NULL, by TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS progress (
    id INTEGER PRIMARY KEY, case_id TEXT NOT NULL, hours_used REAL NOT NULL,
    done_percent REAL NOT NULL, unpriced_hours REAL NOT NULL, by TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS overrun_decisions (
    id INTEGER PRIMARY KEY, case_id TEXT NOT NULL, level TEXT NOT NULL, choice TEXT,
    why TEXT, by TEXT, at TEXT);
"""
OPTIONS = ("absorb", "reduce_scope", "change_request")


@dataclass(frozen=True)
class Alert:
    kind: str     # used, burn_gap, unpriced
    level: str    # amber, red, stop
    detail: str


class AfterDeal:
    def __init__(self, db_path: Path, auth: StaffAuth, catalog: Catalog,
                 client: ClientApprovals | None = None):
        self.db_path, self.auth, self.catalog, self.client = db_path, auth, catalog, client
        self.audit, self.clock = auth.audit, auth.clock
        self.rules = _load("after_deal.toml")
        db = sqlite3.connect(db_path)
        try:
            db.executescript(SCHEMA)
        finally:
            db.close()

    # ---- change requests: priced by code, approved by the client first ----

    def open_change(self, case_id: str, text: str, decision_id: int | None = None) -> int:
        with connect(self.db_path) as db:
            number = db.execute("INSERT INTO change_requests (case_id, text, decision) VALUES"
                                " (?,?,?)", (case_id, text[:1500], decision_id)).lastrowid
        self.audit.append("change_desk", "change.open", "open", case_id=case_id,
                          details={"change": number})
        return number

    def price_change(self, case_id: str, number: int, items: list[Item]) -> Quote:
        """items are already estimated (the Estimator). The price comes from the engine."""
        quote = pricing.build_quote(self.catalog, items)
        with connect(self.db_path) as db:
            db.execute("UPDATE change_requests SET status = 'priced', item = ? WHERE id = ? AND"
                       " case_id = ?", (f"change-{number}", number, case_id))
        return quote

    def work_allowed(self, case_id: str, number: int) -> bool:
        """No work on a change before the client approves it with a code."""
        return self.client is not None and self.client.is_approved(case_id, f"change-{number}")

    # ---- the learning step ----

    def record_actual(self, session: str, case_id: str, req: str, estimated: float,
                      real: float, outcome: str) -> None:
        """Only a person enters real hours. Nothing here changes the past-project data."""
        who = self.auth.require(session, "enter_project_hours", case_id)
        if estimated <= 0 or real <= 0 or not outcome.strip():
            raise Denied("hours must be above zero and the outcome must be written")
        with connect(self.db_path) as db:
            db.execute("INSERT INTO actuals (case_id, req, estimated, real, outcome, by, at)"
                       " VALUES (?,?,?,?,?,?,?)", (case_id, req, estimated, real, outcome[:300],
                                                   f"staff:{who.name}", self.clock.now().isoformat()))
        self.audit.append(f"staff:{who.name}", "learning.record", "saved", case_id=case_id)

    def accuracy(self) -> dict:
        """Estimate versus real, and a note for the Owner if errors keep the same direction."""
        with connect(self.db_path) as db:
            rows = db.execute("SELECT estimated, real FROM actuals").fetchall()
        rule = self.rules["learning"]
        errors = [(real - est) / est * 100 for est, real in rows]
        notice = ""
        if len(errors) >= rule["min_projects"]:
            direction = max(sum(e > 0 for e in errors), sum(e < 0 for e in errors)) / len(errors)
            if direction >= rule["same_direction_share"] and abs(mean(errors)) >= rule["min_average_error"]:
                notice = ("estimates are usually too " + ("low" if mean(errors) > 0 else "high")
                          + ": the Owner should update rates (needs a second person to approve)")
        return {"projects": len(errors), "average_error_percent": round(mean(errors), 1) if errors
                else None, "notice": notice}

    # ---- overrun alerts ----

    def record_progress(self, session: str, case_id: str, hours_used: float, done_percent: float,
                        unpriced_hours: float = 0) -> None:
        who = self.auth.require(session, "enter_project_hours", case_id)
        if hours_used < 0 or unpriced_hours < 0 or not 0 <= done_percent <= 100:
            raise Denied("numbers out of range")
        with connect(self.db_path) as db:
            db.execute("INSERT INTO progress (case_id, hours_used, done_percent, unpriced_hours,"
                       " by, at) VALUES (?,?,?,?,?,?)", (case_id, hours_used, done_percent,
                                                         unpriced_hours, f"staff:{who.name}",
                                                         self.clock.now().isoformat()))

    def check_overrun(self, case_id: str, budget_hours: float) -> list[Alert]:
        with connect(self.db_path) as db:
            row = db.execute("SELECT hours_used, done_percent, unpriced_hours FROM progress WHERE"
                             " case_id = ? ORDER BY id DESC LIMIT 1", (case_id,)).fetchone()
        if row is None:
            return []
        rule, alerts = self.rules["overrun"], []
        used, done, unpriced = row[0] / budget_hours * 100, row[1], row[2] / budget_hours * 100
        for level, limit in (("stop", rule["used_stop"]), ("red", rule["used_red"]),
                             ("amber", rule["used_amber"])):
            if used >= limit:
                alerts.append(Alert("used", level, f"{used:.0f}% of the budget is used"))
                break
        gap = used - done
        for level, limit in (("red", rule["burn_gap_red"]), ("amber", rule["burn_gap_amber"])):
            if gap >= limit:
                alerts.append(Alert("burn_gap", level, f"used {used:.0f}% but done {done:.0f}%"))
                break
        for level, limit in (("red", rule["unpriced_red"]), ("amber", rule["unpriced_amber"])):
            if unpriced >= limit:
                alerts.append(Alert("unpriced", level, f"{unpriced:.1f}% of the work is unpriced"))
                break
        if alerts:
            with connect(self.db_path) as db:
                top = "stop" if any(a.level == "stop" for a in alerts) else (
                    "red" if any(a.level == "red" for a in alerts) else "amber")
                waiting = db.execute("SELECT 1 FROM overrun_decisions WHERE case_id = ? AND"
                                     " level = ? AND choice IS NULL", (case_id, top)).fetchone()
                if not waiting:
                    db.execute("INSERT INTO overrun_decisions (case_id, level) VALUES (?,?)",
                               (case_id, top))
            self.audit.append("overrun", "overrun.alert", top, case_id=case_id,
                              details={"alerts": [f"{a.kind}:{a.level}" for a in alerts]})
        return alerts

    def work_blocked(self, case_id: str) -> bool:
        """At 100% the work stops until the Owner decides."""
        with connect(self.db_path) as db:
            return db.execute("SELECT 1 FROM overrun_decisions WHERE case_id = ? AND level ="
                              " 'stop' AND choice IS NULL", (case_id,)).fetchone() is not None

    def decide_overrun(self, session: str, case_id: str, choice: str, why: str) -> None:
        """The Owner picks one of three options. Absorbing the cost needs a reason."""
        who = self.auth.require(session, "owner_decide", case_id)
        if choice not in OPTIONS or not why.strip():
            raise Denied("choose absorb, reduce_scope, or change_request, with a reason")
        with connect(self.db_path) as db:
            row = db.execute("SELECT id FROM overrun_decisions WHERE case_id = ? AND choice IS"
                             " NULL ORDER BY id DESC LIMIT 1", (case_id,)).fetchone()
            if row is None:
                raise Denied("no alert is waiting for a decision")
            db.execute("UPDATE overrun_decisions SET choice = ?, why = ?, by = ?, at = ? WHERE"
                       " id = ?", (choice, why[:300], f"staff:{who.name}",
                                   self.clock.now().isoformat(), row[0]))
        self.audit.append(f"staff:{who.name}", "overrun.decide", choice, case_id=case_id,
                          details={"why": why[:300]})
