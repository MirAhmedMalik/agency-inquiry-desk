"""Free tests: the SRS routes exist only when the dashboard has an SRS flow."""

from types import SimpleNamespace

from services.dashboard.app import build_app


def paths(ctx):
    return {r.path for r in build_app(ctx).routes}


def test_srs_routes_are_added_with_a_flow():
    found = paths(SimpleNamespace(auth=None, panel=None, srs=object()))
    assert {"/srs", "/srs/{case}", "/srs/{case}/cse_ok", "/srs/{case}/owner"} <= found


def test_no_srs_routes_without_a_flow():
    assert not any(p.startswith("/srs") for p in paths(SimpleNamespace(auth=None, panel=None)))