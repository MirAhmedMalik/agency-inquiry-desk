"""Plain code that decides which agent runs next. It sends nothing itself: every
AI-written draft waits for a human.
"""

import json
from dataclasses import dataclass

from services.front_desk.agents import discovery, input_guard
from services.front_desk.discovery_case import CaseFile
from services.front_desk.intake.pipeline import Intake
from shared.auth.agents import AgentAuth
from shared.auth.approvals import Target, content_hash
from shared.database import connect
from shared.llm import BadReply, LLMLayer


@dataclass
class Coordinator:
    intake: Intake
    cases: CaseFile
    agents: AgentAuth
    small_llm: LLMLayer   # Input Guard
    strong_llm: LLMLayer  # Discovery

    def handle(self, case_id: str) -> discovery.Turn:
        """Work on the client's emails not yet handled. Safe to run again."""
        state = self.cases.state(case_id)
        new = self._new_emails(case_id, state["last_held"])
        if not new:
            return discovery.Turn(state["status"], reason="nothing new")
        text = "\n\n".join(e["text"] for _, e in new)
        try:
            self._may_use_llm("input_guard", case_id)
            guard = input_guard.review(self.small_llm, case_id, new[0][1]["subject"], text,
                                       self.intake.config["patterns"]["injection"])
            if guard.status != "ok":
                return self._to_human(case_id, new[-1][0], guard.status, guard.reason)
            self._may_use_llm("discovery", case_id)
            turn = discovery.run_round(self.strong_llm, self.cases, case_id, guard.summary,
                                       held_up_to=new[-1][0])
        except BadReply:
            return self._to_human(case_id, new[-1][0], "needs_human",
                                  "the AI reply had the wrong form twice")
        if turn.email:
            self._draft(case_id, turn)
        return turn

    def _may_use_llm(self, agent: str, case_id: str) -> None:
        key = self.agents.issue(agent, case_id)
        self.agents.require(agent, key, case_id, "llm")

    def _new_emails(self, case_id: str, after: int) -> list[tuple[int, dict]]:
        if not self.intake.held(case_id):  # nothing before consent
            return []
        with connect(self.intake.db_path) as db:
            rows = db.execute("SELECT id, content FROM held_text WHERE case_id = ? AND id > ?"
                              " ORDER BY id", (case_id, after)).fetchall()
        return [(i, json.loads(self.intake.box.decrypt(c.encode()))) for i, c in rows]

    def _to_human(self, case_id: str, held_id: int, status: str, reason: str) -> discovery.Turn:
        state = self.cases.state(case_id)
        state["status"], state["last_held"] = "needs_human", held_id
        self.cases.save(case_id, state)
        with connect(self.intake.db_path) as db:
            db.execute("UPDATE cases SET status = ? WHERE case_id = ?",
                       ("quarantined" if status == "quarantine" else "needs_human", case_id))
        return discovery.Turn("needs_human", reason=reason)

    def _draft(self, case_id: str, turn: discovery.Turn) -> None:
        """Save the draft and put it in the approval queue."""
        version = self.cases.state(case_id)["rounds"] + (turn.status == "summary")
        item = f"discovery_{turn.status}"
        number = self.agents.approvals.request(
            Target("approve_outgoing", case_id, item, version, content_hash(turn.email)),
            {"discovery"})
        with connect(self.intake.db_path) as db:
            db.execute("INSERT INTO drafts VALUES (?,?)",
                       (number, self.intake.box.encrypt(turn.email.encode()).decode()))

    def draft_text(self, approval_number: int) -> str:
        with connect(self.intake.db_path) as db:
            row = db.execute("SELECT content FROM drafts WHERE approval_id = ?",
                             (approval_number,)).fetchone()
        return self.intake.box.decrypt(row[0].encode()).decode()
