"""SRS version 2 and up. A case in "drafting" (CSE, Approver, client or QA sent it back) gets
the next version: the SRS Writer sees the reason, code builds and checks everything else.
Once per version. A failed AI call is retried; an unusable answer goes to a human.
"""

from services.back_office.agents import qa_reviewer, srs_writer
from services.back_office.review_runner import _load
from services.back_office.srs import model
from services.back_office.brief_key import newest_key
from services.back_office.srs_build import _facts, _quote
from shared.alerts import raise_alert
from shared.auth import Denied
from shared.database import connect

SCHEMA = ("CREATE TABLE IF NOT EXISTS srs_rebuilds (case_id TEXT NOT NULL, version INTEGER NOT NULL,"
          " PRIMARY KEY (case_id, version))")


def run_rebuilds(office, flow, inbox_db, stopped=lambda case: False,
                 write=srs_writer.write) -> list[tuple[str, str]]:
    with connect(flow.db_path) as db:
        db.execute(SCHEMA)
        rows = db.execute("SELECT case_id, version FROM srs_flow WHERE state = 'drafting'"
                          " AND version >= 1 ORDER BY case_id").fetchall()
        built = {tuple(r) for r in db.execute("SELECT case_id, version FROM srs_rebuilds")}
    done = []
    for case, version in rows:
        if (case, version) in built or stopped(case):
            continue
        try:
            result = _rebuild(office, flow, inbox_db, case, version, write)
        except Denied as problem:  # stopped, or the state moved on
            done.append((case, f"skipped: {problem}"))
            continue
        except Exception as error:  # not marked: tried again next pass
            office.audit.append("back_office", "srs_rebuild", f"failed: {type(error).__name__}",
                                case_id=case)
            done.append((case, f"failed: {type(error).__name__}"))
            continue
        with connect(flow.db_path) as db:
            db.execute("INSERT OR IGNORE INTO srs_rebuilds VALUES (?, ?)", (case, version))
        office.audit.append("back_office", "srs_rebuild", result[:100], case_id=case)
        done.append((case, result))
    return done


def _rebuild(office, flow, inbox_db, case, version, write) -> str:
    old = _load(flow, case, version)
    quote = _quote(office, case)
    business, goal = _facts(inbox_db, case, newest_key(office, case)[1])
    reason = flow.status(case).get("note") or "the reviewers asked for changes"
    words, why = write(office.strong_llm, case, business, goal, quote, [reason])
    if words is None:
        raise_alert(flow.db_path, "needs_human", f"{case}: SRS rebuild: writer: {why}")
        return f"needs human: writer: {why}"
    reply = office.results.latest(newest_key(office, case)[0], "reply") or {}
    flags = (office.results.latest(newest_key(office, case)[0], "risk2") or {}).get("flags", [])
    risks = [" ".join(str(v) for v in f.values())[:300] for f in flags]
    solution = reply.get("solution", "none")
    document = model.build(office.catalog, quote, version + 1, business, goal, words, risks,
                           "" if solution == "none" else solution)
    problems = qa_reviewer.code_checks(document, quote, office.catalog)
    if problems:
        message = "needs human: " + "; ".join(p.text for p in problems)[:150]
        raise_alert(flow.db_path, "needs_human", f"{case}: SRS rebuild: {message}")
        return message
    changed = flow.submit(case, document, old)
    return f"version {version + 1} submitted ({len(changed)} changed)"