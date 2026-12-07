"""Runs the AI reviews of the SRS: QA when a case is in "qa", Ops review when it is in "ops".
Once per SRS version and stage. A failed AI call records nothing and is tried again.
Humans still sign off (QA Lead, Ops Lead) on the dashboard.
"""

import json

from services.back_office.agents import ops_review, qa_reviewer
from services.back_office.handoff import srs_from_dict
from services.back_office.srs_build import _quote
from shared.auth import Denied
from shared.database import connect

SCHEMA = ("CREATE TABLE IF NOT EXISTS srs_runs (case_id TEXT NOT NULL, version INTEGER NOT NULL,"
          " stage TEXT NOT NULL, PRIMARY KEY (case_id, version, stage))")


def _load(flow, case: str, version: int):
    with connect(flow.db_path) as db:
        row = db.execute("SELECT * FROM srs_versions WHERE case_id = ? AND version = ?",
                         (case, version)).fetchone()
    if row is None:
        raise ValueError("no such SRS version")
    return srs_from_dict(json.loads(row[3]))


def run_reviews(office, flow, qa=qa_reviewer.review, ops=ops_review.review,
                quote_of=_quote) -> list[tuple[str, str]]:
    with connect(flow.db_path) as db:
        db.execute(SCHEMA)
        rows = db.execute("SELECT case_id, state, version FROM srs_flow WHERE state IN"
                          " ('qa', 'ops') ORDER BY case_id").fetchall()
        finished = {tuple(r) for r in db.execute("SELECT case_id, version, stage FROM srs_runs")}
    done = []
    for case, stage, version in rows:
        if (case, version, stage) in finished:
            continue
        try:
            srs = _load(flow, case, version)
            if stage == "qa":
                problems = qa(office.strong_llm, case, srs, quote_of(office, case), office.catalog)
                result = f"qa: {len(problems)} problems -> {flow.record_qa(case, problems)}"
            else:
                questions = ops(office.strong_llm, case, srs)
                if questions is None:
                    result = "ops: unreadable answer, a human must read the SRS"
                else:
                    flow.record_ops(case, questions)
                    result = f"ops: {len(questions)} questions saved"
        except Denied as problem:  # stopped, or the state moved on
            done.append((case, f"skipped: {problem}"))
            continue
        except Exception as error:  # not marked: tried again next pass
            office.audit.append("back_office", "review_runner", f"failed: {type(error).__name__}",
                                case_id=case)
            done.append((case, f"failed: {type(error).__name__}"))
            continue
        with connect(flow.db_path) as db:
            db.execute("INSERT OR IGNORE INTO srs_runs VALUES (?, ?, ?)", (case, version, stage))
        office.audit.append("back_office", "review_runner", result[:100], case_id=case)
        done.append((case, result))
    return done