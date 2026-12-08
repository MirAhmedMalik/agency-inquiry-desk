"""Open client questions go to the Front Desk once (client_question). Answers come back
(client_answer): the text is saved and the question is closed. Safe to run twice.
"""

from shared import output_checks
from shared.alerts import raise_alert
from shared.database import connect

SCHEMA = ("CREATE TABLE IF NOT EXISTS question_sent (question_id INTEGER PRIMARY KEY);"
          "CREATE TABLE IF NOT EXISTS srs_answers (question_id INTEGER PRIMARY KEY,"
          " answer TEXT NOT NULL)")


def _tables(db) -> None:
    for statement in SCHEMA.split(";"):
        db.execute(statement)


async def send_client_questions(flow, send) -> list[tuple[str, str]]:
    """send(case_id, body) -> "accepted" / "duplicate" / "rejected"."""
    with connect(flow.db_path) as db:
        _tables(db)
        rows = db.execute("SELECT id, case_id, text FROM srs_questions WHERE status = 'open'"
                          " AND (to_who = 'client' OR affects_client = 1) AND id NOT IN"
                          " (SELECT question_id FROM question_sent) ORDER BY id").fetchall()
    done = []
    for number, case, text in rows:
        found = output_checks.problems([text[:500]])
        if found:  # the Front Desk would refuse it too; never mark it as sent, ask a human to reword it
            raise_alert(flow.db_path, "needs_human",
                        f"{case}: client question {number} was not sent ({'; '.join(found)[:120]}). Reword it.")
            done.append((case, f"question {number} blocked: not sent"))
            continue
        try:
            result = await send(case, {"question_id": str(number), "question": text[:500]})
        except Exception as error:  # Front Desk down: tried again next pass
            done.append((case, f"will retry: {type(error).__name__}"))
            continue
        if result in ("accepted", "duplicate"):
            with connect(flow.db_path) as db:
                db.execute("INSERT OR IGNORE INTO question_sent VALUES (?)", (number,))
        done.append((case, f"client_question {result}"))
    return done


def accept_answer(flow, case: str, body: dict) -> str:
    try:
        number = int(body["question_id"])
    except ValueError:
        return "refused: unknown question"
    with connect(flow.db_path) as db:
        _tables(db)
        row = db.execute("SELECT case_id FROM srs_questions WHERE id = ?", (number,)).fetchone()
        if row is None or row[0] != case:
            return "refused: this question belongs to another case"
        db.execute("INSERT OR REPLACE INTO srs_answers VALUES (?, ?)", (number, body["answer"]))
    flow.answer_question(number)
    return "answered"