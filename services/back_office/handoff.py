"""The Handoff agent's code (plain code, no AI): builds the package and drives the tools.

It uses the repo and calendar ONLY through the MCP tool server, and only after the
approved handoff plan exists. The plan shown to the Approver is exactly what runs.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from services.back_office.srs.flow import SrsFlow
from services.back_office.srs.model import Gap, Srs, render_technical
from shared.approval_queue import ApprovalQueue
from shared.auth import Denied
from shared.config import _load
from shared.database import connect
from shared.pricing import expected


def srs_from_dict(d: dict) -> Srs:
    pair = lambda rows: tuple(tuple(r) for r in rows)  # noqa: E731
    gaps = tuple(Gap(**{**g, "hours": tuple(g["hours"]), "evidence": tuple(g["evidence"])})
                 for g in d["gaps"])
    return Srs(**{**d, "gaps": gaps, "covered": pair(d["covered"]),
                  "customizations": pair(d["customizations"]), "estimate": pair(d["estimate"]),
                  "not_included": tuple(d["not_included"]), "assumptions": tuple(d["assumptions"]),
                  "open_questions": tuple(d["open_questions"]), "risks": tuple(d["risks"]),
                  "approvals": tuple(d["approvals"])})


def _working_day(start: date, days: int) -> date:
    day = start
    while days > 0:
        day += timedelta(days=1)
        if day.weekday() < 5:
            days -= 1
    return day


@dataclass(frozen=True)
class Plan:
    case_id: str
    version: int
    files: dict[str, str]
    issues: list[tuple[str, str, str]]   # (requirement, title, body)
    events: list[tuple[str, str]]        # (name, day)

    def text(self) -> str:
        """What the Approver reads. Its hash is what the approval is tied to."""
        lines = [f"Handoff plan for {self.case_id}, SRS version {self.version}",
                 "Private repository: yes. Nothing is ever deleted.", "", "Files:"]
        lines += [f"  {path} ({len(text)} characters)" for path, text in sorted(self.files.items())]
        lines += ["", "Tasks (one per requirement):"] + [f"  {t}" for _, t, _ in self.issues]
        lines += ["", "Calendar events:"] + [f"  {name} on {day}" for name, day in self.events]
        digest = hashlib.sha256(json.dumps([self.files, self.issues, self.events],
                                           sort_keys=True).encode()).hexdigest()
        return "\n".join(lines) + f"\n\nPlan fingerprint: {digest}\n"

    def hash(self) -> str:
        from shared.auth.approvals import content_hash
        return content_hash(self.text())


class Handoff:
    def __init__(self, flow: SrsFlow, queue: ApprovalQueue):
        self.flow, self.queue = flow, queue
        self.db_path, self.audit, self.clock = flow.db_path, flow.audit, flow.clock
        self.settings = _load("handoff.toml")

    def build_plan(self, case_id: str) -> Plan:
        if not self.flow.can_hand_off(case_id):
            raise Denied("the SRS does not have every sign-off on its newest version")
        status = self.flow.status(case_id)
        srs = srs_from_dict(self.flow.load(case_id)["srs"])
        with connect(self.db_path) as db:
            signoffs = db.execute("SELECT kind, by, at FROM srs_signoffs WHERE case_id = ?"
                                  " AND version = ? ORDER BY at", (case_id, status["version"])
                                  ).fetchall()
            answered = db.execute("SELECT to_who, text FROM srs_questions WHERE case_id = ?"
                                  " AND status = 'answered'", (case_id,)).fetchall()
        lines = [f"# Package for {case_id}, SRS version {srs.version}", "",
                 "Private. Nothing here is a contract until the client has approved it.", "",
                 "## Sign-offs"] + [f"- {kind}: {by} at {at}" for kind, by, at in signoffs]
        lines += ["", "## Solution used", f"- {srs.solution_id} {srs.solution_name}",
                  "## Settings changes"] + [f"- {r}: {n}" for r, n, _ in srs.customizations]
        lines += ["", "## Agreed estimate (new work only)"] + [
            f"- {n}: PKR {p:,} (range {lo:,} to {hi:,})" for n, lo, p, hi in srs.estimate]
        lines += ["", "## Operations questions answered"] + [f"- ({w}) {t}" for w, t in answered]
        lines += ["", "## Open risks"] + [f"- {r}" for r in srs.risks]
        lines += ["", "Client contact details are kept by the Front Desk, not here."]
        files = {"README.md": f"# {case_id}\n\nStart with docs/SRS.md and docs/PACKAGE.md.\n"
                              "Every task is a GitHub issue with its test.\n",
                 "docs/SRS.md": render_technical(srs), "docs/PACKAGE.md": "\n".join(lines) + "\n"}
        issues = [(g.req, f"{g.req}: {g.text}",
                   f"Priority: {g.priority}\n\nWhy: {g.why}\n\nHow we will know it works: {g.test}"
                   f"\n\nEstimate: {expected(g.hours):.1f} hours (confidence {g.confidence})")
                  for g in srs.gaps]
        # The start is the day of the last sign-off, not today: the plan text stays the same
        # whenever it is rebuilt, so an approval does not go stale overnight.
        start = (date.fromisoformat(max(at for _, _, at in signoffs)[:10]) if signoffs
                 else self.clock.now().date())
        kickoff = _working_day(start, self.settings["kickoff_after_working_days"])
        total_days = max(1, round(sum(expected(g.hours) for g in srs.gaps)
                                  / self.settings["hours_per_working_day"]))
        parts = self.settings["milestones"]
        events = [("kickoff", kickoff.isoformat())] + [
            (f"milestone-{n}", _working_day(kickoff, max(1, round(total_days * n / parts))
                                            ).isoformat()) for n in range(1, parts + 1)]
        return Plan(case_id, srs.version, files, issues, events)

    def request_approval(self, plan: Plan) -> tuple[int, object]:
        """The Owner or an Approver approves; the handoff agent prepared it."""
        return self.queue.add("approve_handoff", plan.case_id, "handoff", plan.text(),
                              {"handoff_agent"})

    async def run(self, client, agent: str, key: str, plan: Plan, token: str) -> dict:
        """Drive the tool server. Safe to call again after a crash or failure: finished
        actions are skipped and the unfinished ones are completed."""
        case_id, results = plan.case_id, {}

        async def call(tool, **arguments):
            reply = await client.call_tool(tool, {"agent": agent, "key": key, "case_id": case_id,
                                                  **arguments})
            if reply.is_error:  # the tool server refused: stop at once
                raise Denied(reply.content[0].text[:200])
            return json.loads(reply.content[0].text)

        version = self._approved_version(case_id)
        started = await call("start_handoff", token=token, plan_hash=plan.hash(), version=version)
        run_id = started["run_id"]
        results["repo"] = await call("github_create_repo", run_id=run_id)
        for path, text in sorted(plan.files.items()):
            results[f"file:{path}"] = await call("github_put_file", run_id=run_id, path=path,
                                                 text=text)
        for req, title, body in plan.issues:
            results[f"issue:{req}"] = await call("github_create_issue", run_id=run_id, req=req,
                                                 title=title, body=body)
        for name, day in plan.events:
            results[f"event:{name}"] = await call("calendar_create_event", run_id=run_id,
                                                  name=name, day=day)
        failed = {k: v["reason"] for k, v in results.items() if v["status"] == "failed"}
        if failed:  # nothing is rolled back; a human is told
            self.audit.append("handoff_agent", "handoff.run", "NEEDS HUMAN",
                              case_id=case_id, details={"failed": sorted(failed)})
            return {"finished": False, "failed": failed, "run_id": run_id}
        done = await call("finish_handoff", run_id=run_id)
        finished = done["status"] == "finished"
        if finished:
            self.flow.mark_handed_off(case_id)
        self.audit.append("handoff_agent", "handoff.run", "finished" if finished else "open",
                          case_id=case_id)
        return {"finished": finished, "failed": {}, "run_id": run_id}

    def _approved_version(self, case_id: str) -> int:
        with connect(self.db_path) as db:
            row = db.execute("SELECT version FROM approvals WHERE case_id = ? AND item ="
                             " 'handoff' ORDER BY version DESC LIMIT 1", (case_id,)).fetchone()
        return row[0]

    def welcome_draft(self, case_id: str) -> tuple[int, object]:
        """A fixed, plain welcome message. A human approves it before it is sent."""
        from services.front_desk import outbound
        return self.queue.add("approve_outgoing", case_id, "welcome",
                              outbound.render("welcome", case_id), {"handoff_agent"},
                              ("welcome after handoff",))
