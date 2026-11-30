"""Proposal Writer: only the plain words. Every number is added by code."""

import json
from dataclasses import dataclass

from shared import output_checks
from shared.llm import LLMLayer, LLMRequest
from shared.pricing import Quote


@dataclass(frozen=True)
class Words:
    intro: str
    needs: dict[str, str]  # requirement ID -> plain sentence


def write(llm: LLMLayer, case_id: str, business: str, quote: Quote) -> tuple[Words | None, str]:
    """(words, "") or (None, why a human must look)."""
    offered = {i.req: i.text for i in quote.items if i.label != "not_possible"}
    data = json.dumps({"business": business,
                       "needs": [{"req": k, "text": v} for k, v in offered.items()]},
                      ensure_ascii=False)
    answer = llm.complete(LLMRequest("proposal_writer", "proposal_writer", 1, data,
                                     {"intro": str, "needs": list}, case_id=case_id,
                                     max_output_tokens=8000))
    rows = answer["needs"]
    if not all(isinstance(r, dict) and set(r) == {"req", "plain"}
               and isinstance(r["plain"], str) and 0 < len(r["plain"].strip()) <= 250
               for r in rows):
        return None, "badly formed answer"
    needs = {r["req"]: r["plain"].strip() for r in rows}
    if len(rows) != len(needs) or set(needs) != set(offered):
        return None, "the words must cover exactly the offered needs"
    intro = answer["intro"].strip()
    if not 0 < len(intro) <= 600:
        return None, "the opening is empty or too long"
    found = output_checks.problems([intro, *needs.values()])
    if found:
        return None, "; ".join(found)
    return Words(intro, needs), ""
