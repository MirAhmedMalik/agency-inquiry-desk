import copy
from datetime import datetime, timezone

import pytest

from shared.audit import AuditLog
from shared.clock import FakeClock
from shared.config import app_config
from shared.control import Control, Stopped
from shared.database import create_database
from shared.llm import (
    BadReply, CapReached, LLMLayer, LLMPaused, LLMRequest, MissingRecording,
    ProviderError, ProviderReply,
)

GOOD = '{"answer": "yes"}'


class FakeProvider:
    def __init__(self, replies, name="fake", usd=0.0):
        self.name, self.model, self.calls = name, "fake-1", 0
        self.usd_per_million_input = self.usd_per_million_output = usd
        self.replies = list(replies)

    def complete(self, instructions, client_text, **options):
        self.calls += 1
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return ProviderReply(reply, 100, 10)


@pytest.fixture
def world(tmp_path):
    prompts = tmp_path / "prompts"
    prompts.mkdir()
    (prompts / "demo.v1.txt").write_text("Answer in JSON.", encoding="utf-8")
    create_database(tmp_path / "main.db")
    clock = FakeClock(datetime(2026, 11, 27, 6, 0, tzinfo=timezone.utc))
    audit = AuditLog.create(tmp_path / "audit.db", tmp_path / "audit.key", clock)

    def layer(*providers, mode="live", caps=None):
        config = copy.deepcopy(app_config())
        config["llm"]["caps_usd"].update(caps or {})
        return LLMLayer(mode=mode, db_path=tmp_path / "main.db", audit=audit, config=config,
                        providers=list(providers), clock=clock, prompts_dir=prompts,
                        recordings_dir=tmp_path / "recordings")

    return layer, clock, audit


def ask(text="hello", case_id="C-1"):
    return LLMRequest("tester", "demo", 1, text, {"answer": str}, case_id=case_id)


def actions(audit):
    return [(r["action"], r["result"]) for r in audit.read(viewer="test")]


@pytest.mark.parametrize("cap", ["total", "daily", "per_case"])
def test_cap_blocks_a_call_before_it_is_made(world, cap):
    layer, _, audit = world
    provider = FakeProvider([GOOD], usd=1000.0)  # estimate is about 1 USD
    with pytest.raises(CapReached, match=cap):
        layer(provider, caps={"total": 99, "daily": 99, "per_case": 99, cap: 0.01}).complete(ask())
    assert provider.calls == 0
    assert ("llm.cap", "blocked") in actions(audit)


def test_spending_adds_up_and_daily_cap_resets_next_day(world):
    layer, clock, _ = world
    provider = FakeProvider([GOOD] * 3, usd=100.0)  # about 0.1 estimated, 0.011 real
    llm = layer(provider, caps={"total": 9, "daily": 0.31, "per_case": 9, "warn_at": 0.8})
    llm.complete(ask("a" * 2000))                  # estimate 0.307 fits
    with pytest.raises(CapReached, match="daily"):
        llm.complete(ask("b" * 2000))
    clock.advance(days=1)
    llm.complete(ask("b" * 2000))
    assert llm.ledger.total() == pytest.approx(0.022)


def test_warning_near_a_cap(world):
    layer, _, audit = world
    layer(FakeProvider([GOOD], usd=100.0), caps={"per_case": 0.11}).complete(ask())
    assert ("llm.cap", "warning") in actions(audit)


def test_replay_works_with_no_provider(world):
    layer, _, _ = world
    layer(FakeProvider([GOOD]), mode="record").complete(ask())
    assert layer(mode="replay").complete(ask()) == {"answer": "yes"}


def test_replay_never_calls_a_provider(world):
    layer, _, _ = world
    provider = FakeProvider([GOOD])
    with pytest.raises(MissingRecording):
        layer(provider, mode="replay").complete(ask())
    assert provider.calls == 0


def test_identical_call_uses_the_saved_answer(world):
    layer, _, _ = world
    provider = FakeProvider([GOOD])
    llm = layer(provider)
    assert llm.complete(ask()) == llm.complete(ask())
    assert provider.calls == 1


def test_wrong_form_gets_one_retry_then_a_human(world):
    layer, _, _ = world
    assert layer(FakeProvider(["nonsense", GOOD])).complete(ask("one")) == {"answer": "yes"}
    provider = FakeProvider(['{"answer": 5}', '{"answer": "y", "extra": 1}', GOOD])
    with pytest.raises(BadReply):
        layer(provider).complete(ask("two"))
    assert provider.calls == 2


def test_fallback_rests_the_failing_provider(world):
    layer, clock, _ = world
    broken = FakeProvider([ProviderError("down"), GOOD], name="first")
    backup = FakeProvider([GOOD, GOOD], name="second")
    llm = layer(broken, backup)
    llm.complete(ask("one"))
    llm.complete(ask("two"))
    assert (broken.calls, backup.calls) == (1, 2)
    clock.advance(seconds=301)
    llm.complete(ask("three"))
    assert broken.calls == 2


def test_stopped_system_makes_no_calls(world):
    layer, _, _ = world
    provider = FakeProvider([GOOD])
    llm = layer(provider)
    Control(llm.db_path).stop_case("C-1", "test")
    with pytest.raises(Stopped):
        llm.complete(ask())
    assert provider.calls == 0


def test_all_providers_down_pauses_and_alerts(world):
    layer, _, audit = world
    with pytest.raises(LLMPaused):
        layer(FakeProvider([ProviderError("down")])).complete(ask())
    assert ("llm.paused", "alert staff") in actions(audit)
    assert audit.verify() == []
