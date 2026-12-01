"""SRS Writer: words for the gaps only. Code builds everything else."""

import json

from shared import output_checks
from shared.llm import LLMLayer, LLMRequest
from shared.pricing import Quote


def write(llm: LLMLayer, case_id: str, business: str, goal: str, quote: Quote,
          problems_to_fix: list[str] = ()) -> tuple[dict | None, str]:
    """(words, "") or (None, why a human must look)."""
    gaps = [{"req": i.req, "need": i.text, "priority": i.kind}
            for i in quote.items if i.label == "gap"]
    data = {"business": business, "goal": goal, "gaps": gaps}
    if problems_to_fix:
        data["problems_to_fix"] = list(problems_to_fix)
    answer = llm.complete(LLMRequest(
        "srs_writer", "srs_writer", 1, json.dumps(data, ensure_ascii=False),
        {"gaps": list, "assumptions": list, "open_questions": list}, case_id=case_id,
        max_output_tokens=8000))
    rows = answer["gaps"]
    if not all(isinstance(r, dict) and set(r) == {"req", "why", "test", "plain"}
               and all(isinstance(r[k], str) and r[k].strip() for k in ("why", "test", "plain"))
               for r in rows):
        return None, "badly formed gap text"
    by_req = {r["req"]: {k: r[k].strip() for k in ("why", "test", "plain")} for r in rows}
    if len(rows) != len(by_req) or set(by_req) != {g["req"] for g in gaps}:
        return None, "the text must cover exactly the gaps"
    lists = {k: answer[k] for k in ("assumptions", "open_questions")}
    if not all(isinstance(x, str) and 0 < len(x.strip()) <= 300 for v in lists.values()
               for x in v) or any(len(v) > 6 for v in lists.values()):
        return None, "badly formed assumptions or questions"
    found = output_checks.problems([r["plain"] for r in by_req.values()])
    if found:
        return None, "client wording: " + "; ".join(found)
    return {"gaps": by_req, **{k: [x.strip() for x in v] for k, v in lists.items()}}, ""
