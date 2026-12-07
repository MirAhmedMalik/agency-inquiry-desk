"""An open change is matched and estimated under its own key (C-1-chg3), priced by
AfterDeal.price_change, and sent to the Front Desk as change_quote under the REAL case id
(the A2A case id pattern is C-<number>). Once per change. Prices are never sent: the
Front Desk rebuilds them. A change that cannot be priced goes to a human, not retried.
"""

from services.back_office.srs_build import _quote
from services.back_office.work import answer_brief
from shared.a2a import messages
from shared.alerts import raise_alert
from shared.database import connect
from shared.pricing import BadPrice

SCHEMA = ("CREATE TABLE IF NOT EXISTS change_runs (change_id INTEGER PRIMARY KEY,"
          " status TEXT NOT NULL);"
          "CREATE TABLE IF NOT EXISTS change_quote_sent (change_id INTEGER PRIMARY KEY, status TEXT)")


def _tables(db) -> None:
    for statement in SCHEMA.split(";"):
        db.execute(statement)


def key_of(case: str, number: int) -> str:
    return f"{case}-chg{number}"


def _mark(db_path, table: str, number: int, status: str) -> None:
    with connect(db_path) as db:
        _tables(db)
        if table == "runs":
            db.execute("INSERT OR REPLACE INTO change_runs VALUES (?, ?)", (number, status))
        else:
            db.execute("INSERT OR REPLACE INTO change_quote_sent VALUES (?, ?)", (number, status))


def price_open_changes(office, deal, stopped=lambda case: False, answer=answer_brief,
                       quote_of=_quote) -> list[tuple[str, str]]:
    with connect(deal.db_path) as db:
        _tables(db)
        rows = db.execute("SELECT id, case_id, text FROM change_requests WHERE status = 'open'"
                          " AND id NOT IN (SELECT change_id FROM change_runs) ORDER BY id"
                          ).fetchall()
    done = []
    for number, case, text in rows:
        if stopped(case):
            continue
        key = key_of(case, number)
        try:
            reply = answer(office, key, text[:2000], [text[:300]])
            if reply is None:
                result = "needs human: matching"
            else:
                deal.price_change(case, number, list(quote_of(office, key).items))
                result = "priced"
        except BadPrice as problem:
            result = f"needs human: {str(problem)[:100]}"
        except Exception as error:  # not marked: tried again next pass
            office.audit.append("back_office", "change_pricing", f"failed: {type(error).__name__}",
                                case_id=case)
            done.append((case, f"failed: {type(error).__name__}"))
            continue
        if result.startswith("needs human"):
            _mark(deal.db_path, "runs", number, "needs_human")
            raise_alert(deal.db_path, "needs_human", f"{case}: change {number}: {result}")
        office.audit.append("back_office", "change_pricing", result[:100], case_id=case)
        done.append((case, result))
    return done


async def send_change_quotes(office, deal, send) -> list[tuple[str, str]]:
    """send(case_id, body) -> "accepted" / "duplicate" / "rejected"."""
    with connect(deal.db_path) as db:
        _tables(db)
        rows = db.execute("SELECT id, case_id FROM change_requests WHERE status = 'priced'"
                          " AND id NOT IN (SELECT change_id FROM change_quote_sent) ORDER BY id"
                          ).fetchall()
    done = []
    for number, case in rows:
        reply = office.results.latest(key_of(case, number), "reply")
        if reply is None:
            continue
        body = {"change": number, **reply}
        try:
            messages.check_body("change_quote", body)
        except messages.Rejected as problem:  # a human must look; never sent
            _mark(deal.db_path, "sent", number, "needs_human")
            raise_alert(deal.db_path, "needs_human",
                        f"{case}: change {number}: the change quote was refused and not sent")
            office.audit.append("back_office", "change_quote", "needs human", case_id=case,
                                details={"reason": str(problem)[:100]})
            done.append((case, "change quote needs a human"))
            continue
        try:
            result = await send(case, body)
        except Exception as error:  # Front Desk down: tried again next pass
            done.append((case, f"will retry: {type(error).__name__}"))
            continue
        if result in ("accepted", "duplicate"):
            _mark(deal.db_path, "sent", number, "sent")
        done.append((case, f"change_quote {result}"))
    return done