"""Free tests: the client data routes exist only when the dashboard has the client tools."""

from types import SimpleNamespace

from services.dashboard import client_screens
from services.dashboard.app import build_app
from shared.auth.approvals import content_hash
from shared.management import client_rights


def paths(ctx):
    return {r.path for r in build_app(ctx).routes}


def test_client_routes_are_added_with_the_client_tools():
    found = paths(SimpleNamespace(auth=None, panel=None, clients=object()))
    assert {"/client", "/client/{case}", "/client/{case}/request_erase",
            "/client/{case}/approve_erase", "/client/{case}/reject_erase"} <= found


def test_rejecting_a_deletion_needs_a_reason():
    import pytest
    with pytest.raises(ValueError):
        client_screens.reject_erase(None, None, "t", "C-1", {"number": "1", "reason": "  "}, None)


def test_no_client_routes_without_the_client_tools():
    assert not any(p.startswith("/client") for p in paths(SimpleNamespace(auth=None, panel=None)))


def test_the_deletion_target_matches_what_propose_erase_builds():
    target = client_screens.target_for("C-1")
    assert (target.action, target.case_id, target.item, target.version) == \
        ("approve_data_deletion", "C-1", "erase", 1)
    assert target.content_hash == content_hash(client_rights.request_text("C-1"))