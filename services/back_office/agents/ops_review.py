"""Ops Review agent: raises clarification questions about the SRS."""

import json
from dataclasses import dataclass

from services.back_office.srs.model import Srs, render_technical
from shared.llm import LLMLayer, LLMRequest


@dataclass(frozen=True)
class Question:
    req: str
    to: str              # client, ops, cse
    text: str
    affects_client: bool


def review(llm: LLMLayer, case_id: str, srs: Srs) -> list[Question] | None:
    """None means the answer was unusable and a human must read the SRS."""
    answer = llm.complete(LLMRequest(
        "ops_review", "ops_review", 1, json.dumps({"srs": render_technical(srs)}),
        {"questions": list}, case_id=case_id, max_output_tokens=8000))["questions"]
    if len(answer) > 8:
        return None
    questions = []
    for q in answer:
        if not (isinstance(q, dict) and set(q) == {"req", "to", "text", "affects_client"}
                and q["to"] in ("client", "ops", "cse") and isinstance(q["req"], str)
                and isinstance(q["text"], str) and 0 < len(q["text"].strip()) <= 300
                and type(q["affects_client"]) is bool):
            return None
        # a question only the client can answer always affects the client
        questions.append(Question(q["req"], q["to"], q["text"].strip(),
                                  q["affects_client"] or q["to"] == "client"))
    return questions
