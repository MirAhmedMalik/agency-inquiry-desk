"""Output Reviewer: code checks first, then a DIFFERENT AI model than the writer.

If anything fails or cannot be checked, the draft does not pass.
"""

import json
from dataclasses import dataclass

from shared import output_checks
from shared.llm import BadReply, LLMLayer, LLMPaused, LLMRequest, MissingRecording


@dataclass(frozen=True)
class Verdict:
    passed: bool
    problems: tuple[str, ...] = ()


def review(llm: LLMLayer, case_id: str, allowed_facts: list[str], ai_texts: list[str]) -> Verdict:
    found = output_checks.problems(ai_texts)
    if found:
        return Verdict(False, tuple(found))
    data = json.dumps({"allowed_facts": allowed_facts, "draft": ai_texts}, ensure_ascii=False)
    try:
        answer = llm.complete(LLMRequest("output_reviewer", "output_reviewer", 1, data,
                                         {"passed": bool, "problems": list}, case_id=case_id,
                                         max_output_tokens=8000))
    except (BadReply, LLMPaused, MissingRecording) as error:  # fail safe
        return Verdict(False, (f"the checker could not run ({type(error).__name__})",))
    reasons = tuple(str(p)[:300] for p in answer["problems"][:10])
    if answer["passed"] and not reasons:
        return Verdict(True)
    return Verdict(False, reasons or ("the checker did not pass it",))
