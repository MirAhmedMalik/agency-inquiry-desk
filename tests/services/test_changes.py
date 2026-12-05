"""Free tests: a decided change order reaches the Back Office once and opens one change."""

import asyncio
import sqlite3
from types import SimpleNamespace

from services.back_office import work
from services.back_office.change_in import accept_change
from services.dashboard.app import build_app
from services.front_desk.agents.scope_watcher import SCHEMA as SCOPE_SCHEMA
from services.front_desk.changes import send_changes


class Audit:
    def __init__(self):
        self.rows = []

    def append(self, *args, **kwargs):
        self.rows.append(args)


def front_db(tmp_path):
    path = tmp_path / "m.db"
    raw = sqlite3.connect(path)
    raw.executescript(SCOPE_SCHEMA)
    raw.executemany(
        "INSERT INTO scope_decisions (case_id, request, suggestion, req, reason, status, choice)"
        " VALUES (?,?,?,?,?,?,?)",
        [("C-1", "Also table booking", "change_order", "", "new", "decided", "change_order"),
         ("C-1", "Add a logo", "included", "R1", "in scope", "decided", "included"),
         ("C-2", "Add chat", "change_order", "", "new", "waiting", None),
         ("C-3", "", "change_order", "", "new", "decided", "change_order")])
    raw.commit()
    raw.close()
    return path


def test_only_decided_change_orders_are_sent_once(tmp_path):
    sent, path, audit = [], front_db(tmp_path), Audit()

    async def send(case, body):
        sent.append((case, body))
        return "accepted"

    first = asyncio.run(send_changes(path, audit, send))
    assert ("C-1", "change_request accepted") in first and ("C-3", "change needs a human") in first
    assert asyncio.run(send_changes(path, audit, send)) == []
    assert sent == [("C-1", {"description": "Also table booking"})] and audit.rows


def test_a_down_back_office_is_retried(tmp_path):
    path = front_db(tmp_path)

    async def down(case, body):
        raise ConnectionError("down")

    result = asyncio.run(send_changes(path, Audit(), down))
    assert ("C-1", "will retry: ConnectionError") in result


def test_the_back_office_opens_one_change_per_text(tmp_path):
    path = tmp_path / "b.db"
    raw = sqlite3.connect(path)
    raw.execute("CREATE TABLE change_requests (id INTEGER PRIMARY KEY, case_id TEXT, text TEXT)")
    raw.commit()
    raw.close()

    def open_change(case, text):
        db = sqlite3.connect(path)
        number = db.execute("INSERT INTO change_requests (case_id, text) VALUES (?,?)",
                            (case, text)).lastrowid
        db.commit()
        db.close()
        return number

    deal = SimpleNamespace(db_path=path, open_change=open_change)
    assert accept_change(deal, "C-1", {"description": "Table booking"}) == "change 1 opened"
    assert accept_change(deal, "C-1", {"description": "Table booking"}).startswith("skipped")


def test_the_message_handler_opens_the_change(monkeypatch):
    seen = []
    monkeypatch.setattr(work, "accept_change", lambda deal, case, body: seen.append(case) or "ok")
    handler = work.make_handler("key", "http://front", SimpleNamespace(audit=Audit()),
                                flow=object(), inbox_db="x", deal=object())
    asyncio.run(handler({"type": "change_request", "case_id": "C-1",
                         "body": {"description": "x"}}))
    assert seen == ["C-1"]


def test_scope_routes_exist_only_with_a_scope_desk():
    ctx = SimpleNamespace(auth=None, panel=None, scope=object())
    paths = {r.path for r in build_app(ctx).routes}
    assert {"/scope", "/scope/{number:int}/decide"} <= paths
    plain = {r.path for r in build_app(SimpleNamespace(auth=None, panel=None)).routes}
    assert not any(p.startswith("/scope") for p in plain)