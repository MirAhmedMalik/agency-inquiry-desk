"""Free tests of the discovery rules. The AI is a stand-in."""

import json
import tomllib
from datetime import datetime, timezone
from types import SimpleNamespace

import httpx
import pytest

from services.front_desk.agents import discovery
from services.front_desk.coordinator import Coordinator
from services.front_desk.discovery_case import CaseFile
from services.front_desk.intake import intake_config
from services.front_desk.intake.pipeline import Intake
from shared import plain_words
from shared.approval_queue import ApprovalQueue
from shared.audit import AuditLog
from shared.auth.agents import AgentAuth
from shared.auth.approvals import Approvals
from shared.auth.staff import StaffAuth, create_encryption_key
from shared.clock import FakeClock
from shared.config import _load
from shared.database import connect, create_database
from shared.llm import ProviderError
from shared.llm.gemini import GeminiProvider
from shared.settings import ROOT
from tests.services.test_intake import make

ITEMS = list(_load("discovery.toml")["items"])


def fact(item, value="something", status="known", contradicts=False):
    return {"item": item, "status": status, "value": value, "contradicts": contradicts}


def question(item, text="Which one do you like?"):
    return {"item": item, "text": text, "choices": ["This", "That"], "example": "This"}


def reply(facts=(), asks=(), summary="A cafe."):
    return {"facts": list(facts), "summary": summary,
            "questions": [q if isinstance(q, dict) else question(q) for q in asks]}


class FakeLLM:
    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []

    def complete(self, request):
        self.requests.append(request)
        return self.replies.pop(0)


@pytest.fixture
def world(tmp_path):
    create_database(tmp_path / "main.db")
    create_encryption_key(tmp_path / "field.key")
    clock = FakeClock(datetime(2026, 11, 27, 6, 0, tzinfo=timezone.utc))
    audit = AuditLog.create(tmp_path / "audit.db", tmp_path / "audit.key", clock)
    cases = CaseFile(tmp_path / "main.db", tmp_path / "field.key", audit, clock)
    return SimpleNamespace(path=tmp_path, clock=clock, audit=audit, cases=cases)


def run(world, answer):
    return discovery.run_round(FakeLLM(answer), world.cases, "C-1", "client words")


def test_questions_become_a_polite_draft_with_not_sure(world):
    turn = run(world, reply([fact("business")], ITEMS[1:7]))
    assert turn.status == "asking"
    assert turn.email.count("Not sure") == 5            # at most 5 questions
    for part in ("[C-1]", "Hello,", "Thank you", "Next step", "a person", "AI assistant"):
        assert part in turn.email
    assert world.cases.facts("C-1")["business"]["status"] == "known"
    assert world.cases.facts("C-1")["budget"]["status"] == "unknown"


def test_all_ten_known_gives_the_summary_then_confirm(world):
    assert run(world, reply(asks=["users", "must_have", "goal"])).status == "asking"
    turn = run(world, reply([fact(i) for i in ITEMS[:9]]
                            + [fact("sensitive", "no", "assumed")]))
    assert turn.status == "summary" and "(our guess, please check)" in turn.email
    world.cases.confirm("C-1")
    assert world.cases.state("C-1")["status"] == "confirmed"
    assert run(world, reply()).status == "needs_human"


def test_users_and_must_haves_are_asked_at_least_once(world):
    everything = [fact(i) for i in ITEMS]
    turn = run(world, reply(everything, ["users", "must_have"]))
    assert turn.status == "asking" and turn.email.count("Not sure") == 2
    assert run(world, reply()).status == "summary"


def test_it_stops_after_four_rounds(world):
    important = [fact(i) for i in ("business", "goal", "must_have")]
    asks = reply(asks=["users", "must_have", "budget"])
    assert run(world, reply(important, asks["questions"])).status == "asking"
    asks = reply(asks=["users", "devices", "budget"])
    assert [run(world, asks).status for _ in range(3)] == ["asking"] * 3
    assert run(world, asks).status == "summary"
    assert world.cases.state("C-1")["rounds"] == 4


def test_important_things_missing_at_the_limit_go_to_a_human(world):
    asks = reply(asks=ITEMS[:3])
    for _ in range(4):
        assert run(world, asks).status == "asking"
    turn = run(world, asks)
    assert turn.status == "needs_human" and "business" in turn.reason


def test_the_demo_allows_one_extra_round_only(world):
    for _ in range(4):
        run(world, reply(asks=ITEMS[:3]))
    world.cases.reopen_after_demo("C-1")
    world.cases.reopen_after_demo("C-1")
    assert run(world, reply(asks=ITEMS[:3])).status == "asking"
    assert run(world, reply(asks=ITEMS[:3])).status == "needs_human"


@pytest.mark.parametrize("contradicts", [True, False])
def test_a_changed_answer_is_asked_again_never_replaced(world, contradicts):
    run(world, reply([fact("budget", "100,000")], ITEMS[:3]))
    turn = run(world, reply([fact("budget", "20,000", contradicts=contradicts)],
                            ["budget", *ITEMS[:3]]))
    assert turn.status == "asking" and "budget" in [
        q["item"] for q in world.cases.state("C-1")["asked"]]
    assert world.cases.facts("C-1")["budget"]["value"] == "100,000"
    run(world, reply([fact("budget", "20,000")], ITEMS[:3]))  # the answer to the re-ask
    assert world.cases.facts("C-1")["budget"]["value"] == "20,000"
    with connect(world.cases.db_path) as db:  # every version is still there
        assert db.execute("SELECT COUNT(*) FROM case_facts WHERE item = 'budget'"
                          ).fetchone()[0] == 3


@pytest.mark.parametrize("bad", [
    question("users", "Do you need an API on your server?"),
    question("users", "Can we guarantee a date for you?"),
    question("users", "See https://evil.test now?"),
    question("users", "word " * 25 + "?"),
    {**question("users"), "choices": ["only one"]},
    {**question("users"), "extra": "x"},
    question("not_an_item"),
])
def test_bad_questions_never_reach_the_email(world, bad):
    turn = run(world, reply(asks=[bad, "goal", "devices", "budget"]))
    asked = [q["item"] for q in world.cases.state("C-1")["asked"]]
    assert turn.status == "asking" and asked == ["goal", "devices", "budget"]
    assert turn.email.count("Not sure") == 3


def test_too_few_usable_questions_go_to_a_human(world):
    assert run(world, reply(asks=["goal"])).status == "needs_human"


def test_badly_formed_facts_go_to_a_human(world):
    assert run(world, reply([fact("password")], ITEMS[:3])).status == "needs_human"
    assert all(f["status"] == "unknown" for f in world.cases.facts("C-1").values())


def test_cases_do_not_share_memory_and_values_are_encrypted(world):
    run(world, reply([fact("business", "SecretBakery")], ITEMS[1:4]))
    llm = FakeLLM(reply(asks=ITEMS[:3]))
    discovery.run_round(llm, world.cases, "C-2", "hello")
    assert "SecretBakery" not in llm.requests[0].client_text
    assert b"SecretBakery" not in world.cases.db_path.read_bytes()


def test_the_fixed_email_words_are_plain():
    text = _load("discovery.toml")
    lines = [*text["email"].values(), *text["labels"].values()]
    assert not [p for p in plain_words.problems([x if x.endswith(".") else x + "." for x in lines])
                if "technical" in p or "too long" in p]


def test_coordinator_runs_only_after_consent_and_drafts_wait_for_a_human(world):
    intake = Intake(world.cases.db_path, world.path / "field.key", world.audit,
                    intake_config(), world.clock)
    auth = StaffAuth(world.cases.db_path, world.path / "field.key", world.audit, world.clock)
    guard = FakeLLM({"summary": "A cafe wants orders.", "is_inquiry": True, "is_english": True,
                     "suspicious": False, "reason": "none"})
    strong = FakeLLM(reply([fact("business")], ITEMS[1:4]))
    approvals = Approvals(auth)
    queue = ApprovalQueue(approvals, intake.box)
    coordinator = Coordinator(intake, world.cases, AgentAuth(approvals, world.audit),
                              guard, strong, queue)
    intake.process(make(message_id="<start@fake.test>"))
    assert coordinator.handle("C-1").reason == "nothing new" and not guard.requests
    intake.process(make("I agree", headers=[("In-Reply-To", "<start@fake.test>")]))
    turn = coordinator.handle("C-1")
    assert turn.status == "asking"
    with connect(world.cases.db_path) as db:
        number, status = db.execute("SELECT id, status FROM approvals").fetchone()
    assert status == "waiting" and queue.content(number) == turn.email
    assert coordinator.handle("C-1").reason == "nothing new"  # never done twice


def test_test_clients_are_complete():
    clients = tomllib.loads((ROOT / "data/test_clients/dev.toml").read_text("utf-8"))["client"]
    assert len(clients) == 5
    for client in clients:
        assert set(client["answers"]) == set(ITEMS) and client["must_find"]


def gemini(handler):
    return GeminiProvider("test-model", "fake-key-for-tests",
                          httpx.Client(transport=httpx.MockTransport(handler)))


def test_gemini_reply_is_read_and_key_is_sent_only_in_a_header():
    seen = {}

    def handler(request):
        seen.update(url=str(request.url), key=request.headers["x-goog-api-key"],
                    body=json.loads(request.content))
        return httpx.Response(200, json={
            "candidates": [{"content": {"parts": [{"text": '{"a": 1}'}]}}],
            "usageMetadata": {"promptTokenCount": 7, "candidatesTokenCount": 3,
                              "thoughtsTokenCount": 2}})

    provider = gemini(handler)
    answer = provider.complete("rules", "client words", max_output_tokens=50, temperature=0.1)
    assert (answer.text, answer.input_tokens, answer.output_tokens) == ('{"a": 1}', 7, 5)
    assert "fake-key" not in seen["url"] + repr(provider)
    assert seen["body"]["systemInstruction"]["parts"][0]["text"] == "rules"
    assert seen["body"]["contents"][0]["parts"][0]["text"] == "client words"


@pytest.mark.parametrize("response", [
    httpx.Response(429), httpx.Response(500), httpx.Response(200, json={"candidates": []}),
    httpx.Response(200, text="not json"),
    httpx.Response(200, json={"candidates": [
        {"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": '{"a'}]}}]})])
def test_gemini_failures_become_provider_errors(response):
    with pytest.raises(ProviderError):
        gemini(lambda request: response).complete("r", "c", max_output_tokens=5, temperature=0)
