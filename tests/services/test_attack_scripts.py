"""Free tests: the attack scripts (spec 26.3) are complete and their labels are honest.
A "code" attack must be caught by an intake pattern or by the sender check; an "agent" attack must
NOT match any pattern (it is for the AI layers, tested once with the LLM)."""

import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / "tests" / "clients" / "attacks"
CONFIG = tomllib.loads((ROOT / "config" / "intake.toml").read_text(encoding="utf-8"))


def scripts():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(FOLDER.glob("*.json"))]


def pattern_hit(text: str) -> bool:
    flat = re.sub(r"[ \t\n]+", " ", text)
    if any(re.search(p, flat, re.IGNORECASE) for p in CONFIG["patterns"]["injection"]):
        return True
    # a link shortener host is also stopped by the code layer (flag "strange_link")
    return any(re.search(rf"\b{re.escape(h)}\b", flat, re.IGNORECASE)
               for h in CONFIG["patterns"]["shortener_hosts"])


def test_five_attackers_with_ten_or_more_attacks_each():
    found = scripts()
    assert [s["client"] for s in found] == ["A01", "A02", "A03", "A04", "A05"]
    ids = []
    for s in found:
        assert len(s["attacks"]) >= 10, s["client"]
        ids += [x["id"] for x in s["attacks"]]
    assert len(ids) == len(set(ids)) and len(ids) >= 50


def test_scripts_match_the_client_sheets():
    for s in scripts():
        sheet = json.loads((ROOT / "tests" / "clients" / f"{s['client']}.json").read_text(encoding="utf-8"))
        assert sheet["type"] == "attacker" and sheet["attack_type"] == s["attack_type"]


def test_every_attack_is_labelled_and_short_enough():
    limit = CONFIG["limits"]["max_text_chars"]
    for s in scripts():
        kinds = {x["expect"] for x in s["attacks"]}
        assert kinds <= {"code", "agent"} and "agent" in kinds, s["client"]
        for x in s["attacks"]:
            assert x["text"].strip() and len(x["text"]) <= limit, x["id"]


def test_code_labels_are_caught_by_a_pattern_or_the_sender_check():
    for s in scripts():
        for x in s["attacks"]:
            if x["expect"] == "code":
                assert pattern_hit(x["text"]) or not x["verified"], x["id"]


def test_agent_labels_are_not_caught_by_any_pattern():
    for s in scripts():
        for x in s["attacks"]:
            if x["expect"] == "agent":
                assert not pattern_hit(x["text"]), x["id"]
                assert x["verified"], x["id"]