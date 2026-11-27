"""Risk Spotter, check 1: code rules first, then the AI. Flags only; humans decide."""

import json
import re
from dataclasses import dataclass

from shared.config import _load
from shared.llm import LLMLayer, LLMRequest

TYPES = ("scam", "out_of_scope", "deadline", "budget", "other")


@dataclass(frozen=True)
class Flag:
    type: str
    reason: str
    source: str  # "rule" or "ai"


def code_flags(text: str) -> list[Flag]:
    patterns = _load("risk.toml")["patterns"]
    names = {"out_of_scope": "out_of_scope", "scam": "scam", "very_short_deadline": "deadline"}
    found = []
    for key, flag_type in names.items():
        for pattern in patterns[key]:
            hit = re.search(pattern, text, re.IGNORECASE)
            if hit:
                found.append(Flag(flag_type, f"the words '{hit.group(0)[:60]}' appear", "rule"))
                break
    return found


def check(llm: LLMLayer, case_id: str, summary: str, needs: list[str]) -> list[Flag]:
    flags = code_flags(" ".join([summary, *needs]))
    data = json.dumps({"summary": summary, "needs": needs}, ensure_ascii=False)
    answers = llm.complete(LLMRequest(
        "risk_spotter", "risk_spotter", 1, data, {"flags": list}, case_id=case_id,
        max_output_tokens=4000))["flags"]
    for answer in answers[:10]:
        if isinstance(answer, dict) and answer.get("type") in TYPES \
                and isinstance(answer.get("reason"), str):
            flags.append(Flag(answer["type"], answer["reason"][:300], "ai"))
        else:  # fail safe: an unreadable flag is still shown to a human
            flags.append(Flag("other", "the AI sent a flag that could not be read", "ai"))
    return flags
