"""Free tests: client questions go out once, answers come back once."""

import asyncio
import sqlite3
from types import SimpleNamespace

from services.back_office.questions_out import accept_answer, send_client_questions
from services.front_desk.questions import Questions


class Audit:
    def append(self, *args, **kwargs):
        pass


def back_flow(tmp_path):
    path = tmp_path / "b.db"
    raw = sqlite3.connect(path)
    raw.execute("CREATE TABLE srs_questions (id INTEGER PRIMARY KEY, case_id TEXT, to_who TEXT,"
                " text TEXT, affects_client INTEGER, status TEXT DEFAULT 'open')")
    raw.executemany("INSERT INTO srs_questions (id, case_id, to_who, text, affects_client)"
                    " VALUES (?,?,?,?,?)", [(1, "C1", "client", "Do you take cards?", 1),
                                            (2, "C1", "ops", "Which phone?", 0)])
    raw.commit()
    raw.close()
    answered = []
    return SimpleNamespace(db_path=path, answer_question=answered.append), answered


def test_only_client_questions_are_sent_once(tmp_path):
    flow, _ = back_flow(tmp_path)
    sent = []

    async def send(case, body):
        sent.append((case, body))
        return "accepted"

    assert asyncio.run(send_client_questions(flow, send)) == [("C1", "client_question accepted")]
    assert asyncio.run(send_client_questions(flow, send)) == []
    assert sent == [("C1", {"question_id": "1", "question": "Do you take cards?"})]


def test_a_down_front_desk_is_retried(tmp_path):
    flow, _ = back_flow(tmp_path)

    async def down(case, body):
        raise ConnectionError("down")

    assert asyncio.run(send_client_questions(flow, down)) == [("C1", "will retry: ConnectionError")]


def test_answers_close_only_their_own_questions(tmp_path):
    flow, answered = back_flow(tmp_path)
    assert accept_answer(flow, "C1", {"question_id": "1", "answer": "Yes"}) == "answered"
    assert answered == [1]
    assert accept_answer(flow, "C9", {"question_id": "1", "answer": "x"}).startswith("refused")
    assert accept_answer(flow, "C1", {"question_id": "zz", "answer": "x"}).startswith("refused")
    assert answered == [1]


def front(tmp_path):
    path = tmp_path / "f.db"
    raw = sqlite3.connect(path)
    raw.execute("CREATE TABLE approvals (case_id TEXT, item TEXT, version INTEGER, status TEXT)")
    raw.execute("INSERT INTO approvals VALUES ('C1', 'question_1', 1, 'approved')")
    raw.commit()
    raw.close()
    added = []
    queue = SimpleNamespace(add=lambda *a: added.append(a) or (1, None))
    desk = SimpleNamespace(intake=SimpleNamespace(db_path=path), queue=queue, audit=Audit())
    return Questions(desk), added, path


BODY = {"question_id": "1", "question": "Do you take cards?"}


def test_question_is_queued_once_for_a_human(tmp_path):
    questions, added, _ = front(tmp_path)
    assert questions.build("C1", BODY) == "queued"
    assert questions.build("C1", BODY) == "already queued"
    action, case, item, text, who = added[0]
    assert (action, case, item, who) == ("approve_outgoing", "C1", "question_1", {"system"})
    assert "Do you take cards?" in text and len(added) == 1


def test_bad_words_are_not_queued(tmp_path):
    questions, added, _ = front(tmp_path)
    result = questions.build("C1", {"question_id": "2", "question": "See http://example.com"})
    assert result.startswith("needs human") and added == []


def test_the_reply_is_an_answer_only_after_the_question_was_sent(tmp_path):
    questions, _, path = front(tmp_path)
    questions.build("C1", BODY)
    assert questions.take_answer("C1", "Yes, cards too.") is False  # not sent yet
    raw = sqlite3.connect(path)
    raw.execute("UPDATE approvals SET status = 'used'")
    raw.commit()
    raw.close()
    assert questions.take_answer("C1", "Yes, cards too.") is True
    assert questions.take_answer("C1", "more words") is False
    sent = []

    async def send(case, body):
        sent.append((case, body))
        return "accepted"

    assert asyncio.run(questions.send_answers(send)) == [("C1", "client_answer accepted")]
    assert asyncio.run(questions.send_answers(send)) == []
    assert sent == [("C1", {"question_id": "1", "answer": "Yes, cards too."})]

def alerts_flow(tmp_path, text):
    flow, _ = back_flow(tmp_path)
    raw = sqlite3.connect(flow.db_path)
    raw.execute("CREATE TABLE alerts (id INTEGER PRIMARY KEY, at TEXT, kind TEXT, detail TEXT,"
                " seen_by TEXT)")
    raw.execute("UPDATE srs_questions SET text = ? WHERE id = 1", (text,))
    raw.commit()
    raw.close()
    return flow


def rows(flow, sql):
    raw = sqlite3.connect(flow.db_path)
    found = raw.execute(sql).fetchall()
    raw.close()
    return found


def test_a_question_that_breaks_the_plain_words_rule_is_not_marked_sent(tmp_path):
    flow = alerts_flow(tmp_path, "Please open https://example.com and tell us?")
    sent = []

    async def send(case, body):
        sent.append(body)
        return "accepted"

    assert asyncio.run(send_client_questions(flow, send)) == [("C1", "question 1 blocked: not sent")]
    assert sent == []
    assert rows(flow, "SELECT * FROM question_sent") == []
    alerts = rows(flow, "SELECT kind, detail FROM alerts")
    assert len(alerts) == 1 and alerts[0][0] == "needs_human" and "Reword" in alerts[0][1]


def test_a_reworded_question_is_sent_on_the_next_pass(tmp_path):
    flow = alerts_flow(tmp_path, "Please open https://example.com and tell us?")
    sent = []

    async def send(case, body):
        sent.append(body)
        return "accepted"

    asyncio.run(send_client_questions(flow, send))
    raw = sqlite3.connect(flow.db_path)
    raw.execute("UPDATE srs_questions SET text = 'Do you take cards?' WHERE id = 1")
    raw.commit()
    raw.close()
    assert asyncio.run(send_client_questions(flow, send)) == [("C1", "client_question accepted")]
    assert sent == [{"question_id": "1", "question": "Do you take cards?"}]
    assert rows(flow, "SELECT question_id FROM question_sent") == [(1,)]


def test_a_blocked_question_does_not_flood_the_alerts(tmp_path):
    flow = alerts_flow(tmp_path, "Please open https://example.com and tell us?")

    async def send(case, body):
        return "accepted"

    for _ in range(3):
        asyncio.run(send_client_questions(flow, send))
    assert len(rows(flow, "SELECT * FROM alerts")) == 1
