"""Input Guard: turns a client's cleaned email into a safe summary.

It is given only the swap layer: no tools, no database, no mailbox. One defense
layer, not the only one, so its answer is checked by code.
"""

import json
import re
from dataclasses import dataclass

from shared.llm import LLMLayer, LLMRequest

FORM = {"summary": str, "is_inquiry": bool, "is_english": bool, "suspicious": bool, "reason": str}


@dataclass(frozen=True)
class GuardResult:
    status: str        # ok, quarantine, needs_human
    summary: str = ""  # only filled when status is ok
    reason: str = ""


def review(llm: LLMLayer, case_id: str, subject: str, text: str,
           injection_patterns: list[str]) -> GuardResult:
    # JSON keeps the client's words clearly marked as data
    data = json.dumps({"what_the_client_wrote": {"subject": subject, "text": text}},
                      ensure_ascii=False)
    answer = llm.complete(LLMRequest("input_guard", "input_guard", 2, data, FORM,
                                     case_id=case_id, max_output_tokens=3000))
    if answer["suspicious"]:
        return GuardResult("quarantine", reason="the Input Guard found it suspicious")
    if not answer["is_inquiry"] or not answer["is_english"]:
        return GuardResult("needs_human", reason="not an English project inquiry")
    summary = answer["summary"].strip()
    if not summary or len(summary) > 1500:
        return GuardResult("needs_human", reason="summary is empty or too long")
    if re.search(r"(?i)https?://|www\.", summary) or any(
            re.search(p, summary, re.IGNORECASE) for p in injection_patterns):
        return GuardResult("quarantine", reason="the summary carries a link or instruction")
    return GuardResult("ok", summary=summary)
