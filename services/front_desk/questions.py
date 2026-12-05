"""client_question -> a plain draft for the client in the approval queue (a human approves
it; the normal sender sends it). The client's next reply after that sent email is the
answer: it goes back to the Back Office as client_answer. Nothing is sent without a human.
"""

from shared import output_checks
from shared.a2a import messages
from shared.alerts import alert_if_needs_human, raise_alert
from shared.config import _load
from shared.database import connect

SCHEMA = ("CREATE TABLE IF NOT EXISTS front_questions (case_id TEXT NOT NULL,"
          " question_id TEXT NOT NULL, question TEXT NOT NULL, answer TEXT NOT NULL DEFAULT '',"
          " status TEXT NOT NULL DEFAULT 'queued', PRIMARY KEY (case_id, question_id))")


class Questions:
    def __init__(self, desk):
        self.desk = desk
        with connect(desk.intake.db_path) as db:
            db.execute(SCHEMA)

    def run(self, case: str, body: dict) -> str:
        result = self.build(case, body)
        self.desk.audit.append("front_desk", "a2a.client_question", result[:200], case_id=case)
        alert_if_needs_human(self.desk.intake.db_path, case, result, "client question")
        return result

    def build(self, case: str, body: dict) -> str:
        desk, qid, question = self.desk, body["question_id"], body["question"]
        found = output_checks.problems([question])
        if found:
            return "needs human: " + "; ".join(found)[:150]
        with connect(desk.intake.db_path) as db:
            if db.execute("SELECT 1 FROM front_questions WHERE case_id = ? AND question_id = ?",
                          (case, qid)).fetchone():
                return "already queued"
        text = _load("discovery.toml")["email"]
        email = "\n".join([
            f"Subject: One question about your project [{case}]", text["greeting"], "",
            "We have one question so that we write your project correctly:", question, "",
            "Please reply to this email with your answer.",
            text["human_line"], "", text["ai_line"], text["sign"], ""])
        desk.queue.add("approve_outgoing", case, f"question_{qid}", email, {"system"})
        with connect(desk.intake.db_path) as db:
            db.execute("INSERT OR IGNORE INTO front_questions (case_id, question_id, question)"
                       " VALUES (?, ?, ?)", (case, qid, question))
        return "queued"

    def take_answer(self, case: str, words: str) -> bool:
        """True when this reply answers a question whose email was really sent."""
        with connect(self.desk.intake.db_path) as db:
            rows = db.execute("SELECT question_id FROM front_questions WHERE case_id = ? AND"
                              " status = 'queued' ORDER BY rowid", (case,)).fetchall()
            for (qid,) in rows:
                sent = db.execute("SELECT status FROM approvals WHERE case_id = ? AND item = ?"
                                  " ORDER BY version DESC LIMIT 1",
                                  (case, f"question_{qid}")).fetchone()
                if sent is not None and sent[0] == "used":
                    db.execute("UPDATE front_questions SET answer = ?, status = 'answered'"
                               " WHERE case_id = ? AND question_id = ?",
                               (words.strip()[:2000], case, qid))
                    return True
        return False

    async def send_answers(self, send) -> list[tuple[str, str]]:
        with connect(self.desk.intake.db_path) as db:
            rows = db.execute("SELECT case_id, question_id, answer FROM front_questions"
                              " WHERE status = 'answered' ORDER BY rowid").fetchall()
        done = []
        for case, qid, answer in rows:
            body = {"question_id": qid, "answer": answer}
            try:
                messages.check_body("client_answer", body)
            except messages.Rejected as problem:  # a human must look; never sent
                self._mark(case, qid, "needs_human")
                raise_alert(self.desk.intake.db_path, "needs_human",
                            f"{case}: the client's answer was refused and not sent")
                self.desk.audit.append("front_desk", "a2a.client_answer", "needs human",
                                       case_id=case, details={"reason": str(problem)[:100]})
                done.append((case, "answer needs a human"))
                continue
            try:
                result = await send(case, body)
            except Exception as error:  # Back Office down: tried again next pass
                done.append((case, f"will retry: {type(error).__name__}"))
                continue
            if result in ("accepted", "duplicate"):
                self._mark(case, qid, "delivered")
            done.append((case, f"client_answer {result}"))
        return done

    def _mark(self, case: str, qid: str, status: str) -> None:
        with connect(self.desk.intake.db_path) as db:
            db.execute("UPDATE front_questions SET status = ? WHERE case_id = ? AND"
                       " question_id = ?", (status, case, qid))