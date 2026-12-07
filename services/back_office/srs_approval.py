"""approval_result for the SRS: burn the one-use token, then record the Approver's decision.
Safe to run twice: it does nothing unless the SRS is waiting for internal approval.
"""

import json

from services.back_office.handoff import srs_from_dict
from services.back_office.srs.model import render_plain
from shared.auth import Denied
from shared.auth.approvals import Target
from shared.database import connect


def accept_internal(flow, case: str, body: dict) -> str:
    if body["decision"] != "approved":
        return "ignored: rejections are recorded by the Approver's own decision"
    if flow.status(case)["state"] != "internal_approval":
        return "skipped: the SRS is not waiting for internal approval"
    with connect(flow.db_path) as db:
        row = db.execute("SELECT action, case_id, item, version, content_hash FROM approvals"
                         " WHERE case_id = ? AND item = 'srs' AND version = ?",
                         (case, body["item_version"])).fetchone()
    if row is None:
        raise Denied("no such SRS approval")
    try:
        flow.queue.approvals.consume(body["approval_token"], Target(*row), "back_office")
    except Denied:
        pass  # already used by an earlier try; record_internal checks the decision itself
    return flow.record_internal(case, True)

def plain_body(flow, case: str) -> dict | None:
    """The client's version as fixed lines, or None when it cannot be sent whole."""
    with connect(flow.db_path) as db:
        row = db.execute("SELECT * FROM srs_versions WHERE case_id = ? ORDER BY version DESC"
                         " LIMIT 1", (case,)).fetchone()
    if row is None:
        return None
    lines = [x.strip() for x in render_plain(srs_from_dict(json.loads(row[3]))).splitlines()
             if x.strip()]
    if not lines or len(lines) > 60 or any(len(x) > 300 for x in lines):
        return None
    return {"srs_version": row[1], "lines": lines}


def accept_client(flow, case: str, body: dict) -> str:
    """The client's code approved the plain SRS. Safe to run twice."""
    current = flow.status(case)
    if current["state"] != "client_approval":
        return "skipped: the SRS is not waiting for the client"
    if body["srs_version"] != current["version"]:
        return "skipped: not the newest SRS version"
    return flow.record_client(case, True)