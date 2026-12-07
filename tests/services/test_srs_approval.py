"""Free tests: an approved SRS token moves the SRS on once; other states do nothing."""

import sqlite3
from types import SimpleNamespace

import pytest

from services.back_office.srs_approval import accept_internal
from shared.auth import Denied

BODY = {"item": "srs", "item_version": 1, "decision": "approved", "approval_token": "tok"}


def make(tmp_path, state="internal_approval", used=False, rows=True):
    path = tmp_path / "m.db"
    raw = sqlite3.connect(path)
    raw.execute("CREATE TABLE approvals (action TEXT, case_id TEXT, item TEXT, version INTEGER,"
                " content_hash TEXT)")
    if rows:
        raw.execute("INSERT INTO approvals VALUES ('approve_srs', 'C1', 'srs', 1, 'h')")
    raw.commit()
    raw.close()
    calls = []

    def consume(token, target, by):
        calls.append(("consume", token, target.item, by))
        if used:
            raise Denied("token already used or void")

    flow = SimpleNamespace(
        db_path=path, status=lambda case: {"state": state},
        queue=SimpleNamespace(approvals=SimpleNamespace(consume=consume)),
        record_internal=lambda case, ok: calls.append(("record", ok)) or "client_approval")
    return flow, calls


def test_burns_the_token_and_records_the_approval(tmp_path):
    flow, calls = make(tmp_path)
    assert accept_internal(flow, "C1", BODY) == "client_approval"
    assert calls == [("consume", "tok", "srs", "back_office"), ("record", True)]


def test_a_used_token_from_an_earlier_try_still_finishes(tmp_path):
    flow, calls = make(tmp_path, used=True)
    assert accept_internal(flow, "C1", BODY) == "client_approval"


def test_wrong_state_does_nothing(tmp_path):
    flow, calls = make(tmp_path, state="qa")
    assert accept_internal(flow, "C1", BODY).startswith("skipped") and calls == []


def test_unknown_approval_is_refused(tmp_path):
    flow, calls = make(tmp_path, rows=False)
    with pytest.raises(Denied):
        accept_internal(flow, "C1", BODY)
    assert calls == []