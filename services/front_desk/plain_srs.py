"""srs_plain -> a draft for the client in the approval queue; once a human approves it,
it is sent and a code is issued (the client's reply with the code approves the SRS).
"""

from services.front_desk import outbound
from shared import output_checks
from shared.alerts import alert_if_needs_human
from shared.auth import Denied
from shared.config import _load
from shared.database import connect

SCHEMA = ("CREATE TABLE IF NOT EXISTS plain_srs (case_id TEXT NOT NULL, version INTEGER NOT NULL,"
          " PRIMARY KEY (case_id, version))")


class PlainSrs:
    def __init__(self, desk):
        self.desk = desk
        with connect(desk.intake.db_path) as db:
            db.execute(SCHEMA)

    def run(self, case: str, body: dict) -> str:
        result = self.build(case, body)
        self.desk.audit.append("front_desk", "a2a.srs_plain", result[:200], case_id=case)
        alert_if_needs_human(self.desk.intake.db_path, case, result, "plain SRS")
        return result

    def build(self, case: str, body: dict) -> str:
        desk, version = self.desk, body["srs_version"]
        found = output_checks.problems(body["lines"])
        if found:
            return "needs human: " + "; ".join(found)[:150]
        with connect(desk.intake.db_path) as db:
            if db.execute("SELECT 1 FROM plain_srs WHERE case_id = ? AND version = ?",
                          (case, version)).fetchone():
                return "already queued"
        text = _load("discovery.toml")["email"]
        email = "\n".join([
            f"Subject: Please confirm what we will build [{case}]", text["greeting"], "",
            "Here is what we will build for you. Read it carefully. If it is right, reply with",
            "the code we send you. If something is wrong, reply and tell us what to change.", "",
            *[x if x.startswith("-") or len(x) < 40 and not x.endswith(".") else x
              for x in body["lines"]], "",
            text["human_line"], "", text["ai_line"], text["sign"], ""])
        desk.queue.add("approve_outgoing", case, "srs_plain", email, {"system"})
        with connect(desk.intake.db_path) as db:
            db.execute("INSERT OR IGNORE INTO plain_srs VALUES (?, ?)", (case, version))
        return "queued"


def act_on_plain(client, queue, intake, outbox) -> list[tuple[int, str]]:
    """Send each approved plain SRS once, then issue the code."""
    done = []
    for number, target, token in queue.ready():
        if target.action != "approve_outgoing" or target.item != "srs_plain":
            continue
        try:
            outbound.send(queue.approvals, intake, token, target, queue.content(number), outbox)
            client.send_code(target)
            result = "sent with code"
        except (Denied, ValueError) as problem:
            result = f"refused: {problem}"
            queue.audit.append("sender", "ready_action", "refused", case_id=target.case_id,
                               details={"request": number, "reason": str(problem)[:120]})
        queue.clear(number)
        done.append((number, result))
    return done