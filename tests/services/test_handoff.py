"""Free tests: no duplicates, everything private, crash recovery, no deleting."""

import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest
from mcp.client import Client

from mcp_servers.backends import FakeCalendar, FakeGitHub, RealCalendar, RealGitHub, Refused
from shared.config import _load

OWNER = _load("handoff.toml")["allowed_owner"]  # the tests follow the configured account
from mcp_servers.handoff_server import HandoffTools, build_server
from services.back_office import handoff as handoff_module
from services.back_office.agents.ops_review import Question
from services.back_office.srs import model
from shared.auth import Denied
from shared.auth.agents import AgentAuth
from shared.control import Control
from shared.database import connect
from tests.services.test_srs import approve, srs, to_internal, world  # noqa: F401


@pytest.fixture
def ready(world):  # noqa: F811
    """A case whose SRS has every sign-off, a plan, and its approved token."""
    flow = world.flow
    number, _ = to_internal(world)
    approve(world, number)
    flow.record_internal("C-1", True)
    flow.record_client("C-1", True)
    flow.record_qa("C-1", [])
    flow.qa_signoff(world.login("qa_lead"), "C-1")
    ids = flow.record_ops("C-1", [Question("R3", "ops", "Which points rate?", False)])
    flow.answer_question(ids[0])
    flow.ops_signoff(world.login("ops_lead"), "C-1")
    agents = AgentAuth(world.queue.approvals, world.audit)
    github, calendar = FakeGitHub(owner=OWNER), FakeCalendar()
    tools = HandoffTools(flow.db_path, agents, world.audit, github, calendar, world.clock)
    handoff = handoff_module.Handoff(flow, world.queue)
    plan = handoff.build_plan("C-1")
    request, _ = handoff.request_approval(plan)
    token = approve(world, request, "owner_a")
    key = agents.issue("handoff", "C-1")

    def run(token=token, key=key, plan=plan, case_tools=tools):
        async def go():
            try:
                async with Client(build_server(case_tools)) as client:
                    return await handoff.run(client, "handoff", key, plan, token)
            except BaseExceptionGroup as group:  # the tool session wraps the real error
                error = group
                while isinstance(error, BaseExceptionGroup):
                    error = error.exceptions[0]
                raise error from None
        return asyncio.run(go())

    return SimpleNamespace(world=world, flow=flow, agents=agents, github=github,
                           calendar=calendar, tools=tools, handoff=handoff, plan=plan,
                           token=token, key=key, run=run)


def test_a_handoff_creates_a_private_repo_tasks_and_events(ready):
    result = ready.run()
    assert result["finished"] and result["failed"] == {}
    repo = ready.github.repos["case-c-1-srs"]
    assert repo["private"] is True and set(repo["files"]) == {
        "README.md", "docs/SRS.md", "docs/PACKAGE.md"}
    assert set(repo["issues"]) == {"C-1:issue:R3"}
    assert "How we will know it works" in repo["issues"]["C-1:issue:R3"]["body"]
    assert list(ready.calendar.events) == [
        f"C-1:event:{n}" for n in ("kickoff", "milestone-1", "milestone-2", "milestone-3")]
    package = repo["files"]["docs/PACKAGE.md"]
    assert "qa:" in package and "client:" in package and "Which points rate?" in package
    assert "@" not in package                       # no client contact details


def test_running_it_again_makes_no_duplicates_and_the_package_is_locked(ready):
    ready.run()
    before = list(ready.github.calls) + list(ready.calendar.calls)
    with pytest.raises(Denied):
        ready.run()                                  # finished: a new run is refused
    assert list(ready.github.calls) + list(ready.calendar.calls) == before
    assert ready.flow.status("C-1")["state"] == "handed_off"
    with pytest.raises(Denied):
        ready.flow.submit("C-1", srs(2))             # changes are change requests now


def test_a_failed_step_is_finished_on_restart_never_repeated(ready):
    ready.github.fail_on.add("create_issue")
    first = ready.run()
    assert not first["finished"] and "issue:R3" in first["failed"]
    assert ready.flow.status("C-1")["state"] == "ready"          # not marked done
    done_before = [c for c in ready.github.calls if c[0] in ("create_repo", "put_file")]
    second = ready.run()                             # same approval, resumed
    assert second["finished"]
    again = [c for c in ready.github.calls if c[0] in ("create_repo", "put_file")]
    assert again == done_before                      # the finished steps were not repeated
    assert [c for c in ready.github.calls if c[0] == "create_issue"] == [
        ("create_issue", "C-1:issue:R3")]
    assert len(ready.calendar.events) == 4


def test_a_crash_after_creating_but_before_noting_is_found_not_repeated(ready):
    # the repo exists, and the ledger only says "started" (the crash happened in between)
    ready.github.create_repo(OWNER, "case-c-1-srs", True)
    with connect(ready.flow.db_path) as db:
        db.execute("INSERT INTO handoff_actions (case_id, key, kind, status)"
                   " VALUES ('C-1', 'repo', 'repo', 'started')")
    assert ready.run()["finished"]
    assert [c for c in ready.github.calls if c[0] == "create_repo"] == [
        ("create_repo", "case-c-1-srs")]             # only the first, made before the "crash"


def test_calendar_failure_is_reported_and_nothing_is_rolled_back(ready):
    ready.calendar.fail_on.add("create_event")
    result = ready.run()
    assert not result["finished"] and list(result["failed"]) == ["event:kickoff"]
    assert "case-c-1-srs" in ready.github.repos      # the repo was not undone
    assert any(r["result"] == "NEEDS HUMAN" for r in ready.world.audit.read(viewer="t"))


def test_nothing_runs_without_the_right_approval(ready):
    other = ready.handoff.build_plan("C-1")
    forged = handoff_module.Plan("C-1", other.version, {**other.files, "docs/X.md": "x"},
                                 other.issues, other.events)
    with pytest.raises(Denied):
        ready.run(plan=forged)                       # a plan nobody approved
    with pytest.raises(Denied):
        ready.run(token="made-up")
    assert not ready.github.repos and not ready.calendar.events


def test_only_the_handoff_agents_own_key_for_this_case_works(ready):
    wrong = ready.agents.issue("matching", "C-1")
    with pytest.raises(Denied):
        ready.run(key=wrong)
    other_case = ready.agents.issue("handoff", "C-2")
    with pytest.raises(Denied):
        ready.run(key=other_case)
    assert not ready.github.repos


def test_the_emergency_stop_halts_a_running_handoff(ready):
    Control(ready.flow.db_path).stop_case("C-1", "test")
    with pytest.raises(Denied):
        ready.run()
    assert not ready.github.repos


def test_the_agent_cannot_choose_names_paths_or_make_things_public(ready):
    async def go():
        async with Client(build_server(ready.tools)) as client:
            args = {"agent": "handoff", "key": ready.key, "case_id": "C-1"}
            started = json.loads((await client.call_tool("start_handoff", {
                **args, "token": ready.token, "plan_hash": ready.plan.hash(),
                "version": ready.handoff._approved_version("C-1")})).content[0].text)
            run = {**args, "run_id": started["run_id"]}
            names = {t.name for t in (await client.list_tools()).tools}
            results = []
            for tool, extra in (("github_put_file", {"path": "../.github/x.md", "text": "x"}),
                                ("github_put_file", {"path": "docs/a.md", "text": "x" * 200000}),
                                ("github_create_issue", {"req": "R1; drop", "title": "t",
                                                         "body": "b"}),
                                ("calendar_create_event", {"name": "party", "day": "2026-12-12"}),
                                ("calendar_create_event", {"name": "kickoff", "day": "tomorrow"})):
                reply = await client.call_tool(tool, {**run, **extra})
                results.append(reply.is_error)
            return names, results

    names, results = asyncio.run(go())
    assert all(results)
    assert not any("delete" in n or "remove" in n or "public" in n for n in names)
    assert not hasattr(FakeGitHub, "delete_repo") and not hasattr(RealGitHub, "delete_repo")
    assert not ready.github.repos


def test_the_fakes_refuse_public_or_foreign_repos_and_overwrites():
    github, calendar = FakeGitHub(owner=OWNER), FakeCalendar()
    with pytest.raises(Refused):
        github.create_repo(OWNER, "x", False)
    with pytest.raises(Refused):
        github.create_repo("someone-else", "x", True)
    github.create_repo(OWNER, "x", True)
    github.put_file(OWNER, "x", "README.md", "one")
    with pytest.raises(Refused):
        github.put_file(OWNER, "x", "README.md", "two")
    with pytest.raises(Refused):
        calendar.create_event("someone-elses-calendar", "m", "t", "2026-12-12")


def real_github(handler):
    return RealGitHub("fake-token-for-tests", httpx.Client(
        base_url="https://api.github.com", transport=httpx.MockTransport(handler)))


def test_real_github_client_sends_only_private_and_checks_the_answer():
    seen = []

    def handler(request):
        seen.append((request.method, request.url.path, json.loads(request.content or b"{}")))
        if request.url.path == "/user/repos":
            return httpx.Response(201, json={"full_name": "ME/x", "private": True,
                                             "owner": {"login": "ME"}})
        if request.url.path.endswith("/issues") and request.method == "GET":
            return httpx.Response(200, json=[{"number": 7, "body": "text <!-- C-1:issue:R3 -->"}])
        return httpx.Response(201, json={"number": 7})

    github = real_github(handler)
    assert github.create_repo("ME", "x", True) == "ME/x"
    assert seen[0][2]["private"] is True
    with pytest.raises(Refused):
        github.create_repo("ME", "x", False)                    # never even sent
    assert github.find_issue("ME", "x", "C-1:issue:R3") == "7"
    assert github.find_issue("ME", "x", "C-1:issue:R9") is None
    assert "fake-token" not in repr(github)
    assert github.create_issue("ME", "x", "C-1:issue:R3", "t", "b") == "7"
    assert "<!-- C-1:issue:R3 -->" in seen[-1][2]["body"]


def test_real_github_refuses_a_repo_that_is_not_private_or_not_ours():
    for answer in ({"full_name": "ME/x", "private": False, "owner": {"login": "ME"}},
                   {"full_name": "OTHER/x", "private": True, "owner": {"login": "OTHER"}}):
        github = real_github(lambda request, a=answer: httpx.Response(201, json=a))
        with pytest.raises(Refused):
            github.create_repo("ME", "x", True)
    down = real_github(lambda request: httpx.Response(500))
    with pytest.raises(Refused):
        down.create_repo("ME", "x", True)


def test_real_calendar_uses_the_one_calendar_and_finds_by_marker():
    seen = []

    def handler(request):
        seen.append((request.method, request.url.path, dict(request.url.params),
                     json.loads(request.content or b"{}")))
        if request.method == "GET":
            return httpx.Response(200, json={"items": [{"id": "abc"}]})
        return httpx.Response(200, json={"id": "new"})

    calendar = RealCalendar("fake-token-for-tests", httpx.Client(
        base_url="https://www.googleapis.com", transport=httpx.MockTransport(handler)))
    assert calendar.create_event("primary", "C-1:event:kickoff", "t", "2026-12-12") == "new"
    assert calendar.find_event("primary", "C-1:event:kickoff") == "abc"
    assert seen[0][1] == "/calendar/v3/calendars/primary/events"
    assert seen[1][2] == {"privateExtendedProperty": "marker=C-1:event:kickoff"}
    assert "fake-token" not in repr(calendar)
    assert calendar.find_event("primary", "x") == "abc"


def test_the_plan_needs_every_signoff_and_the_welcome_waits_for_a_human(world):  # noqa: F811
    handoff = handoff_module.Handoff(world.flow, world.queue)
    world.flow.submit("C-1", srs())
    with pytest.raises(Denied, match="sign-off"):
        handoff.build_plan("C-1")
    # the welcome message is a plain template that waits for a human
    number, _ = handoff.welcome_draft("C-1")
    assert "Welcome" in world.queue.content(number) and "[C-1]" in world.queue.content(number)
    assert [w["item"] for w in world.queue.waiting()] == ["welcome"]


def test_srs_can_be_rebuilt_from_saved_data():
    original = srs()
    again = handoff_module.srs_from_dict(json.loads(json.dumps(
        __import__("dataclasses").asdict(original))))
    assert again == original and again.fingerprint() == original.fingerprint()
    assert model.render_technical(again) == model.render_technical(original)


def test_the_plan_does_not_change_when_it_is_rebuilt_on_a_later_day(ready):
    """An approval must not go stale overnight: the start is the last sign-off day."""
    from datetime import timedelta
    first = ready.handoff.build_plan("C-1")
    clock = ready.world.clock
    real_now = clock.now
    clock.now = lambda: real_now() + timedelta(days=5)
    try:
        later = ready.handoff.build_plan("C-1")
    finally:
        clock.now = real_now
    assert later.text() == first.text() and later.hash() == first.hash()