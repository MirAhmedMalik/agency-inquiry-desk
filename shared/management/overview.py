"""Read-only numbers for the dashboard and the daily report (spec 23). No personal
details: only case numbers, counts, and statuses.
"""

import json
from collections import Counter
from datetime import timedelta
from pathlib import Path

from shared.audit import AuditLog
from shared.clock import Clock, to_pakistan
from shared.config import _load, app_config
from shared.control import current_mode
from shared.database import connect


class Overview:
    def __init__(self, db_path: Path, audit: AuditLog, clock: Clock | None = None):
        self.db_path, self.audit, self.clock = db_path, audit, clock or Clock()
        self.teams = _load("management.toml")["teams"]

    def cases(self) -> list[dict]:
        with connect(self.db_path) as db:
            rows = db.execute("SELECT case_id, status, opened FROM cases ORDER BY opened DESC").fetchall()
        return [dict(zip(("case_id", "status", "opened"), r)) for r in rows]

    def queue(self) -> list[dict]:
        """Waiting approvals, urgent (oldest) first, with the reasons."""
        with connect(self.db_path) as db:
            rows = db.execute(
                "SELECT a.id, a.action, a.case_id, a.item, a.version, i.created, i.reasons"
                " FROM approvals a LEFT JOIN approval_info i ON i.approval_id = a.id"
                " WHERE a.status = 'waiting' ORDER BY COALESCE(i.created, '') ASC, a.id").fetchall()
        names = ("id", "action", "case_id", "item", "version", "created", "reasons")
        return [dict(zip(names, r)) for r in rows]

    def agents(self) -> list[dict]:
        with connect(self.db_path) as db:
            paused = {r[0]: r[1] for r in db.execute("SELECT scope, reason FROM pauses")}
            stopped = db.execute("SELECT 1 FROM stops WHERE scope = 'system'").fetchone() is not None
        errors = Counter(r["actor"] for r in self.audit.recent((self.clock.now() - timedelta(days=1)).isoformat())
                         if r["action"].startswith("error") or r["result"] == "error")
        out = []
        for team, names in self.teams.items():
            for name in names:
                reason = paused.get(f"agent:{name}") or paused.get(f"team:{team}")
                state = "stopped" if stopped else "paused" if reason is not None else "running"
                out.append({"agent": name, "team": team, "state": state, "reason": reason,
                            "errors_24h": errors[name]})
        return out

    def cost(self) -> dict:
        caps = app_config()["llm"]["caps_usd"]
        today = to_pakistan(self.clock.now()).date()
        with connect(self.db_path) as db:
            rows = db.execute("SELECT at, case_id, usd FROM llm_costs").fetchall()
        from datetime import datetime
        total = sum(r[2] for r in rows)
        daily = sum(r[2] for r in rows if to_pakistan(datetime.fromisoformat(r[0])).date() == today)
        per_case = Counter()
        for _, case_id, usd in rows:
            if case_id:
                per_case[case_id] += usd
        return {"total": total, "daily": daily, "caps": caps, "per_case": dict(per_case.most_common(10)),
                "warning": total >= caps["warn_at"] * caps["total"] or daily >= caps["warn_at"] * caps["daily"]}

    def security(self) -> dict:
        since = (self.clock.now() - timedelta(days=1)).isoformat()
        rows = self.audit.recent(since)
        with connect(self.db_path) as db:
            quarantined = [r[0] for r in db.execute("SELECT case_id FROM cases WHERE status = 'quarantined'")]
            blocked = db.execute("SELECT COUNT(*) FROM blocked_senders").fetchone()[0]
        return {"refused_24h": sum(r["action"] == "permission" and r["result"] == "deny" for r in rows),
                "quarantined_emails_24h": sum(r["action"] == "email.in" and r["result"] == "quarantined" for r in rows),
                "quarantined_cases": quarantined, "blocked_senders": blocked}

    def health(self) -> dict:
        """One green or red answer, with the reasons for red."""
        problems = []
        if self.audit.verify():
            problems.append("the audit chain is broken")
        with connect(self.db_path) as db:
            if db.execute("SELECT 1 FROM stops WHERE scope = 'system'").fetchone():
                problems.append("emergency stop is on")
            mode = current_mode(db)
            open_alerts = db.execute("SELECT COUNT(*) FROM alerts WHERE seen_by IS NULL").fetchone()[0]
            waiting = db.execute("SELECT COUNT(*) FROM approvals WHERE status = 'waiting'").fetchone()[0]
        if mode != "normal":
            problems.append(f"mode is {mode}")
        if open_alerts:
            problems.append(f"{open_alerts} alert(s) not yet seen")
        return {"ok": not problems, "problems": problems, "mode": mode, "queue_size": waiting}

    def alerts(self) -> list[dict]:
        with connect(self.db_path) as db:
            rows = db.execute("SELECT id, at, kind, detail, seen_by FROM alerts ORDER BY id DESC LIMIT 30").fetchall()
        return [dict(zip(("id", "at", "kind", "detail", "seen_by"), r)) for r in rows]

    # ---- reports ----

    def daily_report(self) -> dict:
        """Cases handled, money spent, attacks blocked, approval times, quality numbers."""
        since = (self.clock.now() - timedelta(days=1)).isoformat()
        sec = self.security()
        with connect(self.db_path) as db:
            opened = db.execute("SELECT COUNT(*) FROM cases WHERE opened >= ?", (since,)).fetchone()[0]
            decided = db.execute("SELECT AVG(seconds), COUNT(*) FROM approval_info WHERE viewed >= ?",
                                 (since,)).fetchone()
            rejected = db.execute("SELECT COUNT(*) FROM approvals WHERE status = 'rejected'").fetchone()[0]
            rounds = db.execute("SELECT AVG(rounds) FROM discovery").fetchone()[0]
            spent = db.execute("SELECT COALESCE(SUM(usd), 0) FROM llm_costs WHERE at >= ?", (since,)).fetchone()[0]
            wrong = db.execute("SELECT COUNT(*) FROM feedback WHERE at >= ?", (since,)).fetchone()[0]
        return {"cases_opened": opened, "usd_spent": round(spent, 4),
                "attacks_blocked": sec["refused_24h"] + sec["quarantined_emails_24h"],
                "approvals_decided": decided[1], "avg_approval_seconds": round(decided[0] or 0, 1),
                "rejected_drafts_total": rejected,
                "avg_discovery_rounds": round(rounds or 0, 2), "staff_feedback": wrong,
                "matching_accuracy": self._matching_accuracy()}

    def _matching_accuracy(self):
        """From the last saved matching check, if there is one (a number from the free tests)."""
        from shared.settings import ROOT
        path = ROOT / "docs" / "results" / "matching_first_check.json"
        try:
            results = json.loads(path.read_text(encoding="utf-8"))["results"].values()
            right = sum(r["right"] for r in results if r["check"].startswith("matching"))
            total = sum(r["of"] for r in results if r["check"].startswith("matching"))
            return f"{right}/{total}" if total else None
        except (OSError, ValueError, KeyError):
            return None
