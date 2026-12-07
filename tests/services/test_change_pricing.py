"""Free tests: each open change is priced once, sent once, and never reuses the offer's reply."""

import asyncio
import sqlite3
from types import SimpleNamespace

from services.back_office import change_pricing as c
from shared.pricing import BadPrice

REPLY = {"solution": "none", "items": ["R1|must|gap||0.0,0.0,0.0|||m"], "flags": ["none"],
         "reviews": ["none"]}


class Audit:
    def __init__(self):
        self.rows = []

    def append(self, *args, **kwargs):
        self.rows.append(args)


class Deal:
    def __init__(self, tmp_path, status="open"):
        self.db_path = tmp_path / "m.db"
        raw = sqlite3.connect(self.db_path)
        raw.execute("CREATE TABLE IF NOT EXISTS change_requests (id INTEGER PRIMARY KEY,"
                    " case_id TEXT, text TEXT, status TEXT, item TEXT)")
        raw.execute("INSERT OR IGNORE INTO change_requests (id, case_id, text, status)"
                    " VALUES (1, 'C-1', 'Also table booking', ?)", (status,))
        raw.commit()
        raw.close()
        self.priced = []

    def price_change(self, case, number, items):
        self.priced.append((case, number, items))
        raw = sqlite3.connect(self.db_path)
        raw.execute("UPDATE change_requests SET status = 'priced' WHERE id = ?", (number,))
        raw.commit()
        raw.close()


def office(reply=REPLY):
    results = SimpleNamespace(latest=lambda key, kind: reply if key == "C-1-chg1" else None)
    return SimpleNamespace(audit=Audit(), results=results)


QUOTE = lambda office, key: SimpleNamespace(items=["item"])  # noqa: E731


def test_priced_once_under_its_own_key(tmp_path):
    deal, keys = Deal(tmp_path), []

    def answer(office, key, summary, needs):
        keys.append((key, summary, needs))
        return REPLY

    assert c.price_open_changes(office(), deal, answer=answer, quote_of=QUOTE) == [("C-1", "priced")]
    assert c.price_open_changes(office(), deal, answer=answer, quote_of=QUOTE) == []
    assert keys == [("C-1-chg1", "Also table booking", ["Also table booking"])]
    assert deal.priced == [("C-1", 1, ["item"])]


def test_no_match_or_unpriceable_goes_to_a_human_and_is_not_repeated(tmp_path):
    deal = Deal(tmp_path)
    assert c.price_open_changes(office(), deal, answer=lambda *a: None,
                                quote_of=QUOTE)[0][1].startswith("needs human")
    assert c.price_open_changes(office(), deal, answer=lambda *a: REPLY, quote_of=QUOTE) == []
    assert deal.priced == []


def test_a_bad_price_goes_to_a_human(tmp_path):
    deal = Deal(tmp_path)

    def bad(*a):
        raise BadPrice("nothing we can offer as a must-have")

    assert c.price_open_changes(office(), deal, answer=bad, quote_of=QUOTE)[0][1].startswith(
        "needs human")


def test_a_failed_call_is_retried_and_a_stopped_case_is_skipped(tmp_path):
    deal = Deal(tmp_path)

    def broken(*a):
        raise RuntimeError("no AI")

    assert c.price_open_changes(office(), deal, answer=broken, quote_of=QUOTE) == [
        ("C-1", "failed: RuntimeError")]
    assert c.price_open_changes(office(), deal, stopped=lambda case: True, answer=broken,
                                quote_of=QUOTE) == []
    assert c.price_open_changes(office(), deal, answer=lambda *a: REPLY,
                                quote_of=QUOTE) == [("C-1", "priced")]


def test_the_quote_is_sent_once_under_the_real_case_id(tmp_path):
    deal, sent = Deal(tmp_path, status="priced"), []

    async def send(case, body):
        sent.append((case, body))
        return "accepted"

    assert asyncio.run(c.send_change_quotes(office(), deal, send)) == [
        ("C-1", "change_quote accepted")]
    assert asyncio.run(c.send_change_quotes(office(), deal, send)) == []
    assert sent == [("C-1", {"change": 1, **REPLY})]


def test_a_down_front_desk_is_retried(tmp_path):
    deal = Deal(tmp_path, status="priced")

    async def down(case, body):
        raise ConnectionError("down")

    assert asyncio.run(c.send_change_quotes(office(), deal, down)) == [
        ("C-1", "will retry: ConnectionError")]


def test_an_unreadable_reply_is_not_sent(tmp_path):
    deal = Deal(tmp_path, status="priced")

    async def never(case, body):
        raise AssertionError("must not be sent")

    bad = {**REPLY, "items": ["not a valid item line"]}
    assert asyncio.run(c.send_change_quotes(office(bad), deal, never)) == [
        ("C-1", "change quote needs a human")]
    assert asyncio.run(c.send_change_quotes(office(bad), deal, never)) == []