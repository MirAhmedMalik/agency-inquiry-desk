"""The Front Desk's own work loop. It reads the mailbox and moves each case on.

Every pass is safe to run again. AI-written text never leaves without a human:
this loop only queues drafts and sends what a human already approved.
"""

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable

from services.front_desk.accepted import send_accepted, send_srs_approved
from services.front_desk.change_offer import ChangeStore, act_on_changes
from services.front_desk.changes import send_changes
from services.front_desk.actions import act_on_ready
from services.front_desk.back_items import send_back_items
from services.front_desk.client_approval import ClientApprovals
from services.front_desk.coordinator import Coordinator
from services.front_desk.discovery_case import CaseFile
from services.front_desk.intake import intake_config
from services.front_desk.intake.pipeline import Intake
from services.front_desk.offers import OfferStore, act_on_offers
from services.front_desk.plain_srs import act_on_plain
from services.front_desk import scope_intake
from services.front_desk.questions import Questions
from shared.alerts import raise_alert
from shared.approval_queue import ApprovalQueue
from shared.auth.agents import AgentAuth
from shared.auth.approvals import Approvals
from shared.auth.staff import StaffAuth
from shared.database import connect
from shared.llm.factory import build_layer
from services.front_desk import demo_reopen, rebrief, release_hold

SCHEMA = "CREATE TABLE IF NOT EXISTS briefs (case_id TEXT PRIMARY KEY, at TEXT NOT NULL)"
SendBrief = Callable[[str, dict], Awaitable[str]]


@dataclass
class FrontDesk:
    intake: Intake
    coordinator: Coordinator
    client: ClientApprovals
    queue: ApprovalQueue
    inbox: Path
    outbox: Path
    send_brief: SendBrief | None = None
    send_approval: SendBrief | None = None
    send_accepted: SendBrief | None = None
    send_srs_ok: SendBrief | None = None
    send_answer: SendBrief | None = None
    send_change: SendBrief | None = None
    retry: set = field(default_factory=set)  # cases whose Discovery round failed

    def __post_init__(self):
        self.audit = self.queue.audit
        self.questions = Questions(self)
        self.inbox.mkdir(parents=True, exist_ok=True)
        with connect(self.intake.db_path) as db:
            db.execute(SCHEMA)

    async def tick(self) -> list[tuple[str, str]]:
        """One full pass. Returns (case or request, what happened)."""
        done = await asyncio.to_thread(self.work)  # AI calls must not block the server
        if self.send_brief is not None:
            done += await self.send_briefs()
        if self.send_approval is not None:
            done += await send_back_items(self.queue, self.send_approval)
        if self.send_accepted is not None:
            done += await send_accepted(self.client, self.intake.db_path, self.send_accepted)
        if self.send_srs_ok is not None:
            done += await send_srs_approved(self.client, self.intake.db_path, self.send_srs_ok)
        if self.send_answer is not None:
            done += await self.questions.send_answers(self.send_answer)
        if self.send_change is not None:
            done += await send_changes(self.intake.db_path, self.audit, self.send_change)
        return done

    def work(self) -> list[tuple[str, str]]:
        done = self.read_mail()
        for case in sorted(self.retry):
            done.append((case, self.discover(case)))
        done += [(str(n), r) for n, r in act_on_ready(self.queue, self.intake, self.outbox)]
        store = OfferStore(self.intake.db_path)
        done += [(str(n), r) for n, r in act_on_offers(self.client, self.queue, store)]
        done += [(str(n), r) for n, r in act_on_plain(self.client, self.queue, self.intake,
                                                      self.outbox)]
        change_store = ChangeStore(self.intake.db_path)
        done += [(str(n), r) for n, r in act_on_changes(self.client, self.queue, change_store)]
        return done

    def alert_outcome(self, outcome) -> None:
        """A mail that needs a person (attack, not English, stop request, bounce) shows on the dashboard."""
        kinds = {"quarantined": "attacks", "needs_human": "needs_human",
                 "stopped": "needs_human", "paused": "needs_human"}
        kind = kinds.get(outcome.status)
        if kind:
            raise_alert(self.intake.db_path, kind,
                        f"{outcome.case_id}: email {outcome.status}: {getattr(outcome, 'reason', '')}")

    def read_mail(self) -> list[tuple[str, str]]:
        done = []
        for outcome in self.intake.process_folder(self.inbox):
            self.alert_outcome(outcome)
            if outcome.status == "needs_consent":
                self.coordinator.queue_consent(outcome.case_id)
                done.append((outcome.case_id, "consent queued"))
            elif outcome.status == "ready":
                done.append((outcome.case_id, self.client_words(outcome)))
        return done

    def client_words(self, outcome) -> str:
        """A ready email is an approval code, a "yes, that is right", or more answers."""
        case, words = outcome.case_id, outcome.new_words
        if release_hold.release_if_on_hold(self.intake.db_path, case):
            self.audit.append("front_desk", "hold.release", "client wrote back", case_id=case)
        code = self.client.confirm(outcome, words)
        if code is not None:
            return f"code: {code}"
        scope = scope_intake.handle(self, case, words)
        if scope is not None:
            return scope
        if self.coordinator.confirm_summary(case, words):
            return "summary confirmed"
        if self.questions.take_answer(case, words):
            return "question answered"
        if demo_reopen.reopen_if_demo(self.intake.db_path, self.coordinator.cases, self.client, case):
            self.audit.append("front_desk", "demo.reopen", "one extra round", case_id=case)
        return self.discover(case)

    def discover(self, case: str) -> str:
        if self.coordinator.cases.state(case)["status"] in ("confirmed", "needs_human"):
            self.retry.discard(case)
            return "kept for a human"  # later requests go to the Scope Watcher (after the deal)
        try:
            turn = self.coordinator.handle(case)
        except Exception as error:  # kept; tried again on the next pass
            self.retry.add(case)
            self.audit.append("front_desk", "error.discovery", type(error).__name__, case_id=case)
            return f"error: {type(error).__name__}"
        self.retry.discard(case)
        return f"discovery: {getattr(turn, 'status', 'done')}"

    def pending_briefs(self) -> list[str]:
        with connect(self.intake.db_path) as db:
            rows = db.execute("SELECT case_id FROM discovery WHERE status = 'confirmed' AND"
                              " case_id NOT IN (SELECT case_id FROM briefs) ORDER BY case_id"
                              ).fetchall()
        return [r[0] for r in rows]

    def brief(self, case: str) -> dict | None:
        """Only the confirmed facts, in fixed fields. Never the client's own text."""
        cases = self.coordinator.cases
        facts, labels = cases.facts(case), cases.rules["labels"]
        needs = [(f"{labels[item]}: {fact['value']}"
                  + (" (assumed)" if fact["status"] == "assumed" else ""))[:300]
                 for item, fact in facts.items() if fact["value"]][:20]
        if not needs:
            return None
        return {"summary": "; ".join(needs)[:2000], "needs": needs}

    async def send_briefs(self) -> list[tuple[str, str]]:
        done = []
        todo = [(c, 1) for c in self.pending_briefs()] + [
            (c, 2) for c in rebrief.pending(self.intake.db_path)]
        for case, version in todo:
            body = self.brief(case)
            if body is None:
                done.append((case, "no facts: a human must check"))
                continue
            result = await self.send_brief(case, {**body, "brief_version": version})
            if result in ("accepted", "duplicate"):
                at = self.queue.clock.now().isoformat()
                if version == 1:
                    with connect(self.intake.db_path) as db:
                        db.execute("INSERT OR IGNORE INTO briefs VALUES (?, ?)", (case, at))
                rebrief.note_sent(self.intake.db_path, case, version, at)
            self.audit.append("front_desk", "a2a.new_case_brief", result, case_id=case)
            done.append((case, f"brief {result}"))
        return done


def build_front_desk(folder: Path, audit, send_brief: SendBrief | None = None,
                     send_approval: SendBrief | None = None,
                     send_accepted: SendBrief | None = None,
                     send_srs_ok: SendBrief | None = None,
                     send_answer: SendBrief | None = None,
                     send_change: SendBrief | None = None) -> FrontDesk:
    main, key = folder / "main.db", folder / "field.key"
    approvals = Approvals(StaffAuth(main, key, audit))
    intake = Intake(main, key, audit, intake_config())
    queue = ApprovalQueue(approvals, intake.box)
    coordinator = Coordinator(intake, CaseFile(main, key, audit), AgentAuth(approvals, audit),
                              build_layer(main, audit, "small"),
                              build_layer(main, audit, "strong"), queue)
    mail = folder / "mail"
    return FrontDesk(intake, coordinator, ClientApprovals(queue, intake, mail / "outbox"), queue,
                     mail / "inbox", mail / "outbox", send_brief, send_approval, send_accepted,
                     send_srs_ok, send_answer, send_change)