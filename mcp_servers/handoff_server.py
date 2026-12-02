"""The GitHub and Calendar tool server for the Handoff agent.

It checks, by itself and on every call: who is asking (the agent's own key), which
case, that the agent may do this, that the system is not stopped, and that an
approved handoff run exists for that case. The repo name, owner, privacy, file
paths, and calendar are fixed here: the agent cannot choose them. Nothing is ever
deleted or overwritten. Every action has a unique key, so a retry never duplicates.
"""

import json
import re
import sqlite3
from pathlib import Path

from mcp.server.mcpserver import MCPServer

from mcp_servers.backends import Refused
from shared.audit import AuditLog
from shared.auth import Denied
from shared.auth.agents import AgentAuth
from shared.auth.approvals import Target
from shared.clock import Clock
from shared.config import _load
from shared.database import connect

SCHEMA = """
CREATE TABLE IF NOT EXISTS handoff_runs (
    id INTEGER PRIMARY KEY, case_id TEXT NOT NULL, plan_hash TEXT NOT NULL,
    status TEXT NOT NULL, started TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS handoff_actions (
    case_id TEXT NOT NULL, key TEXT NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL,
    external TEXT, reason TEXT, PRIMARY KEY (case_id, key));
"""
FILE_PATH = re.compile(r"README\.md|docs/[A-Za-z0-9_.-]{1,60}\.md")
REQ = re.compile(r"R\d{1,3}")
EVENT_NAME = re.compile(r"kickoff|milestone-\d")
DAY = re.compile(r"20\d\d-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])")


def _result(status: str, **more) -> str:
    return json.dumps({"status": status, **more})


class HandoffTools:
    def __init__(self, db_path: Path, agents: AgentAuth, audit: AuditLog, github, calendar,
                 clock: Clock | None = None, config: dict | None = None):
        self.db_path, self.agents, self.audit = db_path, agents, audit
        self.github, self.calendar = github, calendar
        self.clock = clock or Clock()
        self.config = config or _load("handoff.toml")
        db = sqlite3.connect(db_path)
        try:
            db.executescript(SCHEMA)
        finally:
            db.close()

    # ---- the checks every call goes through ----

    def _run(self, case_id: str, run_id: int) -> None:
        with connect(self.db_path) as db:
            row = db.execute("SELECT status FROM handoff_runs WHERE id = ? AND case_id = ?",
                             (run_id, case_id)).fetchone()
        if row is None or row[0] != "running":
            raise Denied("there is no running, approved handoff for this case")

    def _check(self, agent, key, case_id, run_id, action) -> None:
        self.agents.require(agent, key, case_id, action)
        self._run(case_id, run_id)

    def _repo(self, case_id: str) -> str:
        return f"{self.config['repo_prefix']}-{case_id.lower()}-srs"

    def _do(self, case_id: str, action_key: str, kind: str, find, create) -> str:
        """Once only. If an earlier try crashed halfway, look for the result first."""
        with connect(self.db_path) as db:
            row = db.execute("SELECT status, external FROM handoff_actions WHERE case_id = ?"
                             " AND key = ?", (case_id, action_key)).fetchone()
            if row and row[0] == "done":
                return _result("already_done", external=row[1])
            if row is None:
                db.execute("INSERT INTO handoff_actions (case_id, key, kind, status)"
                           " VALUES (?,?,?, 'started')", (case_id, action_key, kind))
        try:
            existing = find() if row else None   # a "started" or "failed" row may have succeeded
            external = existing or create()
            status = "found_existing" if existing else "created"
            with connect(self.db_path) as db:
                db.execute("UPDATE handoff_actions SET status = 'done', external = ?, reason = NULL"
                           " WHERE case_id = ? AND key = ?", (external, case_id, action_key))
        except Refused as problem:
            with connect(self.db_path) as db:
                db.execute("UPDATE handoff_actions SET status = 'failed', reason = ?"
                           " WHERE case_id = ? AND key = ?", (str(problem)[:200], case_id,
                                                              action_key))
            self.audit.append("handoff_tools", f"handoff.{kind}", "FAILED", case_id=case_id,
                              details={"key": action_key, "reason": str(problem)[:200]})
            return _result("failed", reason=str(problem)[:200])
        self.audit.append("handoff_tools", f"handoff.{kind}", status, case_id=case_id,
                          details={"key": action_key})
        return _result(status, external=external)

    # ---- the tools ----

    def start_handoff(self, agent: str, key: str, case_id: str, token: str, plan_hash: str,
                      version: int) -> str:
        """The approval token is used once, here. Asking again for the same plan
        continues the same run: a half-finished handoff is finished, never repeated."""
        with connect(self.db_path) as db:
            old = db.execute("SELECT id, plan_hash FROM handoff_runs WHERE case_id = ?"
                             " AND status = 'running'", (case_id,)).fetchone()
        if old:
            if old[1] != plan_hash:
                raise Denied("a different handoff is already running for this case")
            self.agents.require(agent, key, case_id, "create_repo")
            return _result("resumed", run_id=old[0])
        with connect(self.db_path) as db:
            if db.execute("SELECT 1 FROM handoff_runs WHERE case_id = ? AND status = 'finished'",
                          (case_id,)).fetchone():
                raise Denied("this case was already handed off: changes are change requests")
        self.agents.require(agent, key, case_id, "start_handoff", token,
                            Target("approve_handoff", case_id, "handoff", version, plan_hash))
        with connect(self.db_path) as db:
            run_id = db.execute("INSERT INTO handoff_runs (case_id, plan_hash, status, started)"
                                " VALUES (?,?, 'running', ?)",
                                (case_id, plan_hash, self.clock.now().isoformat())).lastrowid
        return _result("started", run_id=run_id)

    def finish_handoff(self, agent: str, key: str, case_id: str, run_id: int) -> str:
        self._check(agent, key, case_id, run_id, "create_repo")
        with connect(self.db_path) as db:
            bad = db.execute("SELECT COUNT(*) FROM handoff_actions WHERE case_id = ? AND"
                             " status != 'done'", (case_id,)).fetchone()[0]
            if bad:
                return _result("not_finished", open_actions=bad)
            db.execute("UPDATE handoff_runs SET status = 'finished' WHERE id = ?", (run_id,))
        return _result("finished")

    def github_create_repo(self, agent: str, key: str, case_id: str, run_id: int) -> str:
        self._check(agent, key, case_id, run_id, "create_repo")
        owner, name = self.config["allowed_owner"], self._repo(case_id)
        return self._do(case_id, "repo", "repo",
                        lambda: self.github.find_repo(owner, name),
                        lambda: self.github.create_repo(owner, name, True))

    def github_put_file(self, agent: str, key: str, case_id: str, run_id: int, path: str,
                        text: str) -> str:
        self._check(agent, key, case_id, run_id, "put_file")
        if not FILE_PATH.fullmatch(path) or len(text) > 100_000:
            raise Denied("this file path or size is not allowed")
        owner, name = self.config["allowed_owner"], self._repo(case_id)
        return self._do(case_id, f"file:{path}", "file",
                        lambda: self.github.find_file(owner, name, path),
                        lambda: self.github.put_file(owner, name, path, text))

    def github_create_issue(self, agent: str, key: str, case_id: str, run_id: int, req: str,
                            title: str, body: str) -> str:
        self._check(agent, key, case_id, run_id, "create_issue")
        if not REQ.fullmatch(req) or not 0 < len(title) <= 200 or len(body) > 20_000:
            raise Denied("this issue is not allowed")
        owner, name, marker = self.config["allowed_owner"], self._repo(case_id), \
            f"{case_id}:issue:{req}"
        return self._do(case_id, f"issue:{req}", "issue",
                        lambda: self.github.find_issue(owner, name, marker),
                        lambda: self.github.create_issue(owner, name, marker, title, body))

    def calendar_create_event(self, agent: str, key: str, case_id: str, run_id: int, name: str,
                              day: str) -> str:
        self._check(agent, key, case_id, run_id, "create_event")
        if not EVENT_NAME.fullmatch(name) or not DAY.fullmatch(day):
            raise Denied("this event is not allowed")
        calendar, marker = self.config["calendar_id"], f"{case_id}:event:{name}"
        title = f"{case_id}: {name.replace('-', ' ')}"
        return self._do(case_id, f"event:{name}", "event",
                        lambda: self.calendar.find_event(calendar, marker),
                        lambda: self.calendar.create_event(calendar, marker, title, day))


def build_server(tools: HandoffTools) -> MCPServer:
    """Wraps the tools as an MCP server. Only these tools exist: no delete, no list."""
    server = MCPServer("handoff-tools")
    for method in (tools.start_handoff, tools.finish_handoff, tools.github_create_repo,
                   tools.github_put_file, tools.github_create_issue,
                   tools.calendar_create_event):
        server.add_tool(method)
    return server
