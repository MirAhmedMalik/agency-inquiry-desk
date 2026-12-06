"""Guardrails from spec 19 that had no test: AI line, human on request, verified address only."""
import re
from email import message_from_bytes, policy
from types import SimpleNamespace

from services.front_desk import outbound
from services.front_desk.intake import intake_config
from shared.config import _load

CLIENT = "owner@fake-cafe.test"


def _find(data, key):
    if isinstance(data, dict):
        if key in data:
            return data[key]
        for value in data.values():
            found = _find(value, key)
            if found is not None:
                return found
    return None


def test_every_fixed_message_says_it_is_from_an_ai_assistant():
    templates = _load("templates.toml")
    assert templates
    for name, entry in templates.items():
        assert "AI assistant" in entry["body"], name
    assert "AI assistant" in _find(_load("discovery.toml"), "ai_line")
    assert "AI assistant" in _find(_load("proposal.toml"), "ai_line")


def test_the_client_can_ask_for_a_person_at_any_time():
    patterns = intake_config()["patterns"]["human"]
    for words in ("I want to talk to a person", "Can I speak with a real human please",
                  "please call me", "I need a phone call"):
        assert any(re.search(p, words, re.IGNORECASE) for p in patterns), words
    assert not any(re.search(p, "I want an app for my cafe", re.IGNORECASE) for p in patterns)
    line = _find(_load("discovery.toml"), "human_line")
    assert "talk to a person" in line


def test_mail_goes_only_to_the_verified_address_with_no_copies(tmp_path):
    intake = SimpleNamespace(address_of=lambda case_id: CLIENT,
                             config={"agency": {"address": "desk@agency.test"}})
    path = outbound.deliver(intake, "C-1", "Subject: Hello [C-1]\nSome words.",
                            tmp_path / "outbox", "C-1-test-v1")
    mail = message_from_bytes(path.read_bytes(), policy=policy.default)
    assert mail["To"] == CLIENT
    assert mail["Cc"] is None and mail["Bcc"] is None
    assert mail["From"] == "desk@agency.test"
    assert mail["Auto-Submitted"] == "auto-generated"