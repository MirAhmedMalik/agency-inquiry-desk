"""Demo Guide: picks ready-made solutions to show and writes a short note.

It can only read the catalog. The solution sheet PDFs are built by code, and the
whole email is a DRAFT that a human must approve.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path

from shared import plain_words, sheets
from shared.catalog import Catalog
from shared.catalog_entries import catalog_view
from shared.config import _load
from shared.llm import LLMLayer, LLMRequest


@dataclass(frozen=True)
class Demo:
    status: str                  # draft, no_match, needs_human
    solutions: tuple[str, ...] = ()
    email: str = ""
    attachments: tuple[Path, ...] = ()
    reason: str = ""


def _note_problems(note: str) -> list[str]:
    found = plain_words.problems([note]) if note else ["the note is empty"]
    if re.search(r"(?i)\b(pkr|rs\.?|rupees?|price|discount|free|guarantee\w*|"
                 r"\d+ (days?|weeks?|months?))\b|\d{4,}", note):
        found.append("the note talks about price or time")
    if len(note) > 500:
        found.append("the note is too long")
    return found


def prepare(llm: LLMLayer, catalog: Catalog, case_id: str, facts: dict, folder: Path) -> Demo:
    data = json.dumps({"catalog": catalog_view(catalog),
                       "case": {k: v["value"] for k, v in facts.items() if v["value"]}},
                      ensure_ascii=False)
    answer = llm.complete(LLMRequest("demo_guide", "demo_guide", 1, data,
                                     {"solutions": list, "note": str}, case_id=case_id,
                                     max_output_tokens=4000))
    chosen = answer["solutions"]
    if not chosen:
        return Demo("no_match", reason="no ready-made solution fits; all of it may be new work")
    if len(chosen) > 2 or not all(isinstance(s, str) and s in catalog.solutions
                                  for s in chosen) or len(set(chosen)) != len(chosen):
        return Demo("needs_human", reason="the AI chose solutions that are not allowed")
    note = answer["note"].strip()
    problems = _note_problems(note)
    if problems:
        return Demo("needs_human", reason="the note failed a check: " + problems[0])

    attachments = tuple(sheets.build(catalog, s, folder) for s in chosen)
    text = _load("discovery.toml")["email"]
    names = [f"- {catalog.get(s).name} (attached)" for s in chosen]
    email = "\n".join([
        f"Subject: Examples for you [{case_id}]", text["greeting"], "", text["thanks"], note, "",
        *names, "",
        "Next step: please read the attached pages. Reply with what you like and what is missing.",
        text["human_line"], "", text["ai_line"], text["sign"], ""])
    return Demo("draft", tuple(chosen), email, attachments)
