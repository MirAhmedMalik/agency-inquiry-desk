"""QA Reviewer: code checks first, then an AI read. Planted errors must be caught.

Problems go back to the SRS Writer. If the AI cannot run, that is itself a problem:
an SRS is never passed unchecked.
"""

import json
import re
from dataclasses import dataclass

from services.back_office.srs.model import Srs, render_technical
from shared import pricing
from shared.catalog import Catalog
from shared.config import _load
from shared.llm import BadReply, LLMLayer, LLMPaused, LLMRequest, MissingRecording
from shared.pricing import Quote


@dataclass(frozen=True)
class Problem:
    req: str
    kind: str     # gap, conflict, untestable
    text: str
    source: str   # code, ai


def code_checks(srs: Srs, quote: Quote, catalog: Catalog) -> list[Problem]:
    rules, found = _load("srs.toml")["qa"], []

    def add(req, kind, text):
        found.append(Problem(req, kind, text, "code"))

    for name, value in (("business", srs.business), ("goal", srs.goal)):
        if not value.strip():
            add("all", "gap", f"section 1 has no {name}")
    if srs.gaps and not srs.estimate:
        add("all", "gap", "section 8 has no estimate")
    if not srs.not_included:
        add("all", "gap", "section 6 is empty")
    try:
        pricing.verify(catalog, quote)
    except pricing.BadPrice:
        add("all", "gap", "the estimate does not match the price list")
    gap_items = {i.req: i for i in quote.items if i.label == "gap"}
    if {g.req for g in srs.gaps} != set(gap_items):
        add("all", "gap", "the gaps do not match the matching result")
    seen = {}
    for g in srs.gaps:
        if g.priority not in ("must", "nice"):
            add(g.req, "gap", "priority is missing")
        if not g.why.strip():
            add(g.req, "gap", "there is no reason for this requirement")
        words = re.findall(r"[A-Za-z']+", g.test)
        if not g.test.strip():
            add(g.req, "untestable", "there is no test")
        elif len(words) < rules["min_test_words"] or any(
                re.search(rf"\b{re.escape(v)}\b", g.test, re.IGNORECASE)
                for v in rules["vague_words"]):
            add(g.req, "untestable", "the test is too short or too vague to pass or fail")
        if g.req in gap_items and gap_items[g.req].hours != g.hours:
            add(g.req, "gap", "hours differ from the estimate")
        key = re.sub(r"\W+", " ", g.text.lower()).strip()
        if key in seen:
            add(g.req, "conflict", f"repeats {seen[key]}")
        seen[key] = g.req
    return found


def review(llm: LLMLayer, case_id: str, srs: Srs, quote: Quote, catalog: Catalog,
           only: list[str] | None = None) -> list[Problem]:
    """Whole-document code checks, and an AI read of the whole document. `only`
    (changed requirements) is passed to the AI as the part to look at first."""
    found = code_checks(srs, quote, catalog)
    data = {"srs": render_technical(srs)}
    if only is not None:
        data["look_first_at"] = only
    try:
        answer = llm.complete(LLMRequest(
            "qa_reviewer", "qa_reviewer", 1, json.dumps(data, ensure_ascii=False),
            {"problems": list}, case_id=case_id, max_output_tokens=8000))["problems"]
    except (BadReply, LLMPaused, MissingRecording) as error:  # fail safe
        return found + [Problem("all", "gap", f"the AI check could not run ({type(error).__name__})",
                                "code")]
    for p in answer[:20]:
        if isinstance(p, dict) and set(p) == {"req", "kind", "text"} \
                and p["kind"] in ("gap", "conflict", "untestable") \
                and isinstance(p["text"], str) and isinstance(p["req"], str):
            found.append(Problem(p["req"][:20], p["kind"], p["text"][:300], "ai"))
        else:
            found.append(Problem("all", "gap", "the AI sent a problem that could not be read",
                                 "ai"))
    return found
