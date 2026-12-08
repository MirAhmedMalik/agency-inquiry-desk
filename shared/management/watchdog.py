"""The Watchdog (spec 23). It watches cost, errors, and attacks, and finds stuck cases
and silent agents. When a limit is passed it moves the system to safe mode and raises an
alert. It never resumes by itself: a person must (resume_system / set_mode).
"""

from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from shared.audit import AuditLog
from shared.clock import Clock
from shared.config import _load
from shared.control import current_mode
from shared.database import connect

ATTACK = {("email.in", "quarantined"), ("permission", "deny")}


def _is_error(row: dict) -> bool:
    return row["action"].startswith("error") or row["result"] == "error"


def _is_attack(row: dict) -> bool:
    if row["action"] == "permission" and row["actor"] == "unknown":
        return False  # a page opened with no valid login is not an attack by staff
    return (row["action"], row["result"]) in ATTACK or row["action"].startswith("attack")


class Watchdog:
    def __init__(self, db_path: Path, audit: AuditLog, clock: Clock | None = None,
                 notify: Callable[[str, str], None] | None = None):
        """notify(kind, detail) sends the alert by email; the dashboard always shows it."""
        self.db_path, self.audit, self.clock = db_path, audit, clock or Clock()
        self.notify = notify
        self.limits = _load("management.toml")["watchdog"]
        self.teams = _load("management.toml")["teams"]

    def _alert(self, db, kind: str, detail: str) -> bool:
        """One open alert per kind, so a long problem does not flood the screen."""
        if db.execute("SELECT 1 FROM alerts WHERE kind = ? AND seen_by IS NULL", (kind,)).fetchone():
            return False
        db.execute("INSERT INTO alerts (at, kind, detail) VALUES (?,?,?)",
                   (self.clock.now().isoformat(), kind, detail))
        return True

    def run(self) -> list[str]:
        """One pass. Returns the kinds of alert raised."""
        now = self.clock.now()
        since = (now - timedelta(minutes=self.limits["window_minutes"])).isoformat()
        rows = self.audit.recent(since)
        trips = {}
        with connect(self.db_path) as db:
            spent = db.execute("SELECT COALESCE(SUM(usd), 0) FROM llm_costs WHERE at >= ?",
                               (since,)).fetchone()[0]
        if spent > self.limits["cost_spike_usd"]:
            trips["cost"] = f"{spent:.2f} USD spent in the last {self.limits['window_minutes']} minutes"
        errors = sum(_is_error(r) for r in rows)
        if errors >= self.limits["error_limit"]:
            trips["errors"] = f"{errors} errors in the last {self.limits['window_minutes']} minutes"
        attacks = sum(_is_attack(r) for r in rows)
        if attacks >= self.limits["attack_limit"]:
            trips["attacks"] = f"{attacks} blocked or refused items in the last {self.limits['window_minutes']} minutes"
        broken = self.audit.verify()  # the daily integrity check; cheap enough to run every pass
        if broken:
            trips["audit"] = "the audit chain check failed: " + "; ".join(broken[:3])
        notes = {**trips, **self._stuck(now), **self._silent(now)}
        raised, flipped = [], False
        with connect(self.db_path) as db:
            for kind, detail in notes.items():
                if self._alert(db, kind, detail):
                    raised.append(kind)
            if trips and current_mode(db) == "normal":
                db.execute("INSERT OR REPLACE INTO controls VALUES ('mode', 'safe')")
                flipped = True
        if flipped:  # every switch to safe mode is written down, even if its alert was already open
            self.audit.append("watchdog", "mode.set", "safe", details={"by": "watchdog", "kinds": sorted(trips)})
        for kind in raised:
            tripped = kind in trips
            self.audit.append("watchdog", "watchdog.trigger", "safe_mode" if tripped else "alert",
                              details={"kind": kind, "detail": notes[kind]})
            if self.notify:
                self.notify(kind, notes[kind])
        return raised

    def _stuck(self, now: datetime) -> dict:
        cutoff = (now - timedelta(hours=self.limits["stuck_hours"])).isoformat()
        with connect(self.db_path) as db:
            open_cases = db.execute("SELECT case_id, opened FROM cases WHERE status = 'open'").fetchall()
        # one pass over the audit log is enough: the latest record per case
        latest = {}
        for r in self.audit.recent("0"):
            if r["case_id"]:
                latest[r["case_id"]] = r["at"]
        stuck = sorted(c for c, opened in open_cases if latest.get(c, opened) < cutoff)
        return {"stuck": f"{len(stuck)} open case(s) with no activity: {', '.join(stuck[:10])}"} if stuck else {}

    def _silent(self, now: datetime) -> dict:
        cutoff = (now - timedelta(hours=self.limits["silent_hours"])).isoformat()
        everyone = {a for agents in self.teams.values() for a in agents}
        active = {r["actor"] for r in self.audit.recent(cutoff)} & everyone
        if not active:
            return {}  # nothing ran at all, so no agent is "silent" while others work
        with connect(self.db_path) as db:
            paused = {r[0] for r in db.execute("SELECT scope FROM pauses")}
        quiet = sorted(a for team, agents in self.teams.items() for a in agents
                       if a not in active and f"agent:{a}" not in paused and f"team:{team}" not in paused)
        return {"silent": f"agents with no activity while others worked: {', '.join(quiet)}"} if quiet else {}
