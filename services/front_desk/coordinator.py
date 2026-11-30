"""Plain code that decides which agent runs next. It sends nothing itself: every
AI-written draft waits for a human.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path

from services.front_desk import outbound
from services.front_desk.agents import discovery, input_guard
from services.front_desk.discovery_case import CaseFile
from services.front_desk.intake.pipeline import Intake
from shared.auth.agents import AgentAuth
from shared.approval_queue import ApprovalQueue
from shared.auth.approvals import Target
from shared.database import connect
from shared.llm import BadReply, LLMLayer


@dataclass
class Coordinator:
    intake: Intake
    cases: CaseFile
    agents: AgentAuth
    small_llm: LLMLayer   # Input Guard
    strong_llm: LLMLayer  # Discovery
    queue: ApprovalQueue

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
        self.queue.add("approve_outgoing", case_id, f"discovery_{turn.status}", turn.email,
                       {"discovery"})

    def queue_consent(self, case_id: str) -> tuple[int, Target]:
        """The first message to a new address: a human approves it."""
        return self.queue.add("approve_outgoing", case_id, "consent_notice",
                              outbound.render("consent_notice", case_id), {"system"},
                              ("first message to a new address",))

    def send_draft(self, number: int, token: str, outbox: Path) -> Path:
        """Send an approved text-only draft exactly as it was approved."""
        with connect(self.intake.db_path) as db:
            row = db.execute("SELECT action, case_id, item, version, content_hash"
                             " FROM approvals WHERE id = ?", (number,)).fetchone()
        return outbound.send(self.queue.approvals, self.intake, token, Target(*row),
                             self.queue.content(number), outbox)

    def confirm_summary(self, case_id: str, new_words: str) -> bool:
        """The client said the summary is right. Counts only if the newest summary
        was really sent. new_words must come from an email intake marked ready."""
        patterns = self.intake.config["patterns"]["confirm_summary"]
        if not any(re.search(p, new_words, re.IGNORECASE) for p in patterns):
            return False
        with connect(self.intake.db_path) as db:
            row = db.execute("SELECT status FROM approvals WHERE case_id = ? AND item ="
                             " 'discovery_summary' ORDER BY version DESC LIMIT 1",
                             (case_id,)).fetchone()
        if row != ("used",) or self.cases.state(case_id)["status"] != "summary":
            return False
        self.cases.confirm(case_id)
        return True
