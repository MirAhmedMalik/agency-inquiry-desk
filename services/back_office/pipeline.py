"""Plain code that runs the Back Office agents for a case. Every result is saved as
a new numbered version; nothing is overwritten.
"""

import json
import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path

from services.back_office.agents import matching, risk, translator
from shared.audit import AuditLog
from shared.auth.agents import AgentAuth
from shared.catalog import Catalog
from shared.clock import Clock
from shared.database import connect
from shared.llm import BadReply, LLMLayer

SCHEMA = """
CREATE TABLE IF NOT EXISTS results (
    case_id TEXT NOT NULL,
    kind TEXT NOT NULL,      -- risk1, matching
    version INTEGER NOT NULL,
    at TEXT NOT NULL,
    data TEXT NOT NULL,
    PRIMARY KEY (case_id, kind, version)
);
"""


class Results:
    def __init__(self, db_path: Path, clock: Clock | None = None):
        self.db_path, self.clock = db_path, clock or Clock()
        db = sqlite3.connect(db_path)
        try:
            db.executescript(SCHEMA)
        finally:
            db.close()

    def save(self, case_id: str, kind: str, data: dict) -> int:
        with connect(self.db_path) as db:
            version = db.execute("SELECT COUNT(*) FROM results WHERE case_id = ? AND kind = ?",
                                 (case_id, kind)).fetchone()[0] + 1
            db.execute("INSERT INTO results VALUES (?,?,?,?,?)",
                       (case_id, kind, version, self.clock.now().isoformat(), json.dumps(data)))
        return version

    def latest(self, case_id: str, kind: str) -> dict | None:
        with connect(self.db_path) as db:
            row = db.execute("SELECT data FROM results WHERE case_id = ? AND kind = ?"
                             " ORDER BY version DESC LIMIT 1", (case_id, kind)).fetchone()
        return json.loads(row[0]) if row else None


@dataclass
class BackOffice:
    results: Results
    catalog: Catalog
    agents: AgentAuth
    audit: AuditLog
    small_llm: LLMLayer
    strong_llm: LLMLayer

    def _may(self, agent: str, case_id: str, *actions: str) -> None:
        key = self.agents.issue(agent, case_id)
        for action in actions:
            self.agents.require(agent, key, case_id, action)

    def risk_check(self, case_id: str, summary: str, needs: list[str]) -> list[risk.Flag]:
        self._may("risk_spotter", case_id, "llm")
        try:
            flags = risk.check(self.small_llm, case_id, summary, needs)
        except BadReply:
            flags = [*risk.code_flags(" ".join([summary, *needs])),
                     risk.Flag("other", "the AI check failed; a human must check", "rule")]
        self.results.save(case_id, "risk1", {"flags": [asdict(f) for f in flags]})
        self.audit.append("risk_spotter", "risk.check1", f"{len(flags)} flags", case_id=case_id,
                          details={"types": [f.type for f in flags]})
        return flags

    def match(self, case_id: str, summary: str, needs: list[str]) -> matching.Result | None:
        """None means a human must take over."""
        try:
            self._may("requirements_translator", case_id, "llm")
            requirements = translator.translate(self.strong_llm, case_id, summary, needs)
            if requirements is None:
                self.audit.append("requirements_translator", "translate", "needs human",
                                  case_id=case_id)
                return None
            self._may("matching", case_id, "llm", "read_catalog")
            result = matching.match_requirements(self.strong_llm, self.catalog, case_id,
                                                 requirements)
        except BadReply:
            self.audit.append("matching", "match", "needs human", case_id=case_id)
            return None
        version = self.results.save(case_id, "matching", {
            "requirements": requirements, "matches": [asdict(m) for m in result.matches],
            "solution": result.solution, "also_fits": list(result.also_fits)})
        self.audit.append("matching", "match", "saved", case_id=case_id,
                          details={"version": version,
                                   "labels": [f"{m.req}:{m.label}:{m.proof}"
                                              for m in result.matches]})
        return result
