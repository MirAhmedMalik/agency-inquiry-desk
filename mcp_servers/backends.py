"""What the tool servers talk to: GitHub and Calendar.

There is NO delete function anywhere, and no way to make a public repo. The fake
versions are used in all tests. The real versions are small and are tested only
against recorded replies until the real test accounts exist.
"""

from dataclasses import dataclass, field

import httpx


class Refused(Exception):
    """The backend would not do it (the rules below, or the service said no)."""


# ---------- fakes ----------

@dataclass
class FakeGitHub:
    owner: str = "TEST-ACCOUNT"
    repos: dict = field(default_factory=dict)      # name -> {"private", "files", "issues"}
    fail_on: set = field(default_factory=set)      # action names that fail once, to test crashes
    calls: list = field(default_factory=list)

    def _maybe_fail(self, action: str) -> None:
        if action in self.fail_on:
            self.fail_on.discard(action)
            raise Refused(f"simulated failure in {action}")

    def create_repo(self, owner: str, name: str, private: bool) -> str:
        if not private or owner != self.owner:
            raise Refused("only private repos under the test account")
        self._maybe_fail("create_repo")
        if name in self.repos:
            raise Refused("repo exists")
        self.repos[name] = {"private": True, "files": {}, "issues": {}}
        self.calls.append(("create_repo", name))
        return f"{owner}/{name}"

    def find_repo(self, owner: str, name: str) -> str | None:
        return f"{owner}/{name}" if name in self.repos else None

    def put_file(self, owner: str, repo: str, path: str, text: str) -> str:
        self._maybe_fail("put_file")
        if path in self.repos[repo]["files"]:
            raise Refused("file exists: nothing is overwritten")
        self.repos[repo]["files"][path] = text
        self.calls.append(("put_file", path))
        return path

    def find_file(self, owner: str, repo: str, path: str) -> str | None:
        return path if path in self.repos.get(repo, {"files": {}})["files"] else None

    def create_issue(self, owner: str, repo: str, marker: str, title: str, body: str) -> str:
        self._maybe_fail("create_issue")
        number = len(self.repos[repo]["issues"]) + 1
        self.repos[repo]["issues"][marker] = {"number": number, "title": title, "body": body}
        self.calls.append(("create_issue", marker))
        return str(number)

    def find_issue(self, owner: str, repo: str, marker: str) -> str | None:
        found = self.repos.get(repo, {"issues": {}})["issues"].get(marker)
        return str(found["number"]) if found else None


@dataclass
class FakeCalendar:
    calendar_id: str = "primary"
    events: dict = field(default_factory=dict)     # marker -> event
    fail_on: set = field(default_factory=set)
    calls: list = field(default_factory=list)

    def create_event(self, calendar_id: str, marker: str, title: str, day: str) -> str:
        if calendar_id != self.calendar_id:
            raise Refused("only the one project calendar")
        if "create_event" in self.fail_on:
            self.fail_on.discard("create_event")
            raise Refused("simulated failure in create_event")
        self.events[marker] = {"title": title, "day": day}
        self.calls.append(("create_event", marker))
        return f"event-{len(self.events)}"

    def find_event(self, calendar_id: str, marker: str) -> str | None:
        found = list(self.events).index(marker) + 1 if marker in self.events else None
        return f"event-{found}" if found else None


# ---------- real (REST) ----------

class RealGitHub:
    """GitHub REST API with a token that belongs to the test (machine) account only."""

    def __init__(self, token: str, http: httpx.Client | None = None):
        self._http = http or httpx.Client(base_url="https://api.github.com", timeout=30)
        self._headers = {"Authorization": f"Bearer {token}",
                         "Accept": "application/vnd.github+json"}

    def __repr__(self):
        return "RealGitHub()"  # the token never shows up in logs

    def _call(self, method: str, path: str, **kwargs) -> httpx.Response:
        try:
            return self._http.request(method, path, headers=self._headers, **kwargs)
        except httpx.HTTPError as error:
            raise Refused(f"network: {type(error).__name__}") from None

    def _ok(self, response: httpx.Response) -> dict:
        if response.status_code not in (200, 201):
            raise Refused(f"GitHub said {response.status_code}")
        return response.json()

    def create_repo(self, owner: str, name: str, private: bool) -> str:
        if not private:
            raise Refused("only private repos")
        data = self._ok(self._call("POST", "/user/repos", json={
            "name": name, "private": True, "has_issues": True, "auto_init": False}))
        if data.get("private") is not True or data["owner"]["login"] != owner:
            raise Refused("GitHub made something that is not private, or not ours")
        return data["full_name"]

    def find_repo(self, owner: str, name: str) -> str | None:
        response = self._call("GET", f"/repos/{owner}/{name}")
        return f"{owner}/{name}" if response.status_code == 200 else None

    def put_file(self, owner: str, repo: str, path: str, text: str) -> str:
        import base64
        self._ok(self._call("PUT", f"/repos/{owner}/{repo}/contents/{path}", json={
            "message": f"Add {path}", "content": base64.b64encode(text.encode()).decode()}))
        return path

    def find_file(self, owner: str, repo: str, path: str) -> str | None:
        response = self._call("GET", f"/repos/{owner}/{repo}/contents/{path}")
        return path if response.status_code == 200 else None

    def create_issue(self, owner: str, repo: str, marker: str, title: str, body: str) -> str:
        data = self._ok(self._call("POST", f"/repos/{owner}/{repo}/issues", json={
            "title": title, "body": f"{body}\n\n<!-- {marker} -->"}))
        return str(data["number"])

    def find_issue(self, owner: str, repo: str, marker: str) -> str | None:
        response = self._call("GET", f"/repos/{owner}/{repo}/issues",
                              params={"state": "all", "per_page": 100})
        if response.status_code != 200:
            raise Refused(f"GitHub said {response.status_code}")
        for issue in response.json():
            if f"<!-- {marker} -->" in (issue.get("body") or ""):
                return str(issue["number"])
        return None


class RealCalendar:
    """Google Calendar REST API on the one project calendar. The access token comes
    from the test account's login (set up with Mir)."""

    def __init__(self, access_token: str, http: httpx.Client | None = None):
        self._http = http or httpx.Client(base_url="https://www.googleapis.com", timeout=30)
        self._headers = {"Authorization": f"Bearer {access_token}"}

    def __repr__(self):
        return "RealCalendar()"

    def _call(self, method: str, path: str, **kwargs) -> httpx.Response:
        try:
            return self._http.request(method, path, headers=self._headers, **kwargs)
        except httpx.HTTPError as error:
            raise Refused(f"network: {type(error).__name__}") from None

    def create_event(self, calendar_id: str, marker: str, title: str, day: str) -> str:
        response = self._call("POST", f"/calendar/v3/calendars/{calendar_id}/events", json={
            "summary": title, "start": {"date": day}, "end": {"date": day},
            "extendedProperties": {"private": {"marker": marker}}})
        if response.status_code not in (200, 201):
            raise Refused(f"Calendar said {response.status_code}")
        return response.json()["id"]

    def find_event(self, calendar_id: str, marker: str) -> str | None:
        response = self._call("GET", f"/calendar/v3/calendars/{calendar_id}/events",
                              params={"privateExtendedProperty": f"marker={marker}"})
        if response.status_code != 200:
            raise Refused(f"Calendar said {response.status_code}")
        items = response.json().get("items", [])
        return items[0]["id"] if items else None


class RefreshingCalendar(RealCalendar):
    """RealCalendar that gets a fresh access token from the saved refresh token
    (Google access tokens last about one hour). Nothing secret appears in logs."""

    def __init__(self, client_file, token_file, http=None, auth_http=None):
        super().__init__("", http)
        self._client_file, self._token_file = client_file, token_file
        self._auth_http = auth_http or httpx.Client(timeout=30)
        self._access, self._expires = "", 0.0

    def __repr__(self):
        return "RefreshingCalendar()"

    def _fresh_token(self) -> str:
        import json
        import time
        from pathlib import Path
        if self._access and time.monotonic() < self._expires:
            return self._access
        try:
            client = json.loads(Path(self._client_file).read_text(encoding="utf-8"))["installed"]
            refresh = json.loads(Path(self._token_file).read_text(encoding="utf-8"))["refresh_token"]
            response = self._auth_http.post(client["token_uri"], data={
                "client_id": client["client_id"], "client_secret": client["client_secret"],
                "refresh_token": refresh, "grant_type": "refresh_token"})
            data = response.json() if response.status_code == 200 else {}
        except (OSError, KeyError, ValueError, httpx.HTTPError) as error:
            raise Refused(f"calendar login: {type(error).__name__}") from None
        if "access_token" not in data:
            raise Refused(f"calendar login said {response.status_code}")
        self._access = data["access_token"]
        self._expires = time.monotonic() + max(60, int(data.get("expires_in", 3600)) - 120)
        return self._access

    def _call(self, method: str, path: str, **kwargs) -> httpx.Response:
        self._headers = {"Authorization": f"Bearer {self._fresh_token()}"}
        return super()._call(method, path, **kwargs)


def pick_backends(secrets_dir=None, env_file=".env", environ=None):
    """Real GitHub / Calendar only when their credentials exist; otherwise the fakes."""
    import os
    from pathlib import Path
    values = dict(os.environ if environ is None else environ)
    if environ is None and Path(env_file).exists():
        for line in Path(env_file).read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "GITHUB_TOKEN" and value.strip():
                values.setdefault("GITHUB_TOKEN", value.strip())
    secrets = Path(secrets_dir or os.environ.get("AID_SECRETS_DIR", r"D:\aid-secrets"))
    client, token = secrets / "google_client.json", secrets / "google_token.json"
    github = RealGitHub(values["GITHUB_TOKEN"]) if values.get("GITHUB_TOKEN") else FakeGitHub()
    calendar = (RefreshingCalendar(client, token) if client.exists() and token.exists()
                else FakeCalendar())
    return github, calendar