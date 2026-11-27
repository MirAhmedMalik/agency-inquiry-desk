"""Requirements Translator: plain needs into a list of separate requirements."""

import json

from shared.llm import LLMLayer, LLMRequest


def translate(llm: LLMLayer, case_id: str, summary: str, needs: list[str]) -> list[dict] | None:
    """Numbered requirements, or None if a human must look."""
    data = json.dumps({"summary": summary, "needs": needs}, ensure_ascii=False)
    items = llm.complete(LLMRequest(
        "requirements_translator", "requirements_translator", 1, data,
        {"requirements": list}, case_id=case_id, max_output_tokens=8000))["requirements"]
    good = 0 < len(items) <= 20 and all(
        isinstance(i, dict) and set(i) == {"text", "kind"} and i["kind"] in ("must", "nice")
        and isinstance(i["text"], str) and 0 < len(i["text"].strip()) <= 200 for i in items)
    if not good:
        return None
    return [{"id": f"R{n}", "text": i["text"].strip(), "kind": i["kind"]}
            for n, i in enumerate(items, 1)]
