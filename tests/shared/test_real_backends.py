import json

import httpx
import pytest

from mcp_servers.backends import (FakeCalendar, FakeGitHub, RealGitHub, Refused,
                                  RefreshingCalendar, pick_backends)


def _files(folder):
    (folder / "google_client.json").write_text(json.dumps({"installed": {
        "client_id": "id", "client_secret": "secret",
        "token_uri": "https://oauth.test/token"}}), encoding="utf-8")
    (folder / "google_token.json").write_text(json.dumps({"refresh_token": "r"}), encoding="utf-8")


def _calendar(folder, auth, api):
    return RefreshingCalendar(
        folder / "google_client.json", folder / "google_token.json",
        http=httpx.Client(transport=httpx.MockTransport(api), base_url="https://api.test"),
        auth_http=httpx.Client(transport=httpx.MockTransport(auth)))


def test_refreshing_calendar_gets_one_token_for_two_calls(tmp_path):
    _files(tmp_path)
    logins, seen = [], []

    def auth(request):
        logins.append(request.url.path)
        return httpx.Response(200, json={"access_token": "A1", "expires_in": 3600})

    def api(request):
        seen.append(request.headers["Authorization"])
        return httpx.Response(200, json={"items": [{"id": "e1"}]})

    calendar = _calendar(tmp_path, auth, api)
    assert calendar.find_event("primary", "m") == "e1"
    assert calendar.find_event("primary", "m") == "e1"
    assert len(logins) == 1 and seen == ["Bearer A1", "Bearer A1"]
    assert "A1" not in repr(calendar)


def test_refreshing_calendar_refuses_when_login_fails(tmp_path):
    _files(tmp_path)
    calendar = _calendar(tmp_path, lambda r: httpx.Response(400, json={}),
                         lambda r: httpx.Response(200, json={"items": []}))
    with pytest.raises(Refused):
        calendar.find_event("primary", "m")


def test_pick_backends_uses_fakes_without_credentials(tmp_path):
    github, calendar = pick_backends(tmp_path, env_file=tmp_path / "none.env", environ={})
    assert isinstance(github, FakeGitHub) and isinstance(calendar, FakeCalendar)


def test_pick_backends_uses_real_ones_when_credentials_exist(tmp_path):
    _files(tmp_path)
    github, calendar = pick_backends(tmp_path, env_file=tmp_path / "none.env",
                                     environ={"GITHUB_TOKEN": "x"})
    assert isinstance(github, RealGitHub) and isinstance(calendar, RefreshingCalendar)