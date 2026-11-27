"""Matching agent plus the code rules on top of it (spec 8.3).

The AI suggests a label. Code decides whether the proof allows it: no proof means
it cannot be Covered. Any doubt becomes "needs_human".
"""

import json
from collections import Counter
from dataclasses import dataclass

from shared.catalog import Catalog
from shared.catalog_entries import catalog_view, entries
from shared.llm import LLMLayer, LLMRequest
from shared.search import words

LABELS = ("covered", "configurable", "gap", "not_possible", "needs_human")
PROOF_KIND = {"covered": "D", "configurable": "C"}


@dataclass(frozen=True)
class Match:
    req: str
    text: str
    label: str
    proof: str       # catalog entry ID, or ""
    proof_text: str
    reason: str


@dataclass(frozen=True)
class Result:
    matches: tuple[Match, ...]
    solution: str = ""            # the best-matching solution, "" if none
    also_fits: tuple[str, ...] = ()  # equally good ones: a human chooses

    @property
    def has_gaps(self) -> bool:
        return any(m.label == "gap" for m in self.matches)


def _judge(requirement: dict, answers: list, numbered: dict[str, str]) -> Match:
    def match(label, reason, proof=""):
        return Match(requirement["id"], requirement["text"], label, proof,
                     numbered.get(proof, ""), reason[:300])

    if len(answers) != 1:
        return match("needs_human", "no single answer for this requirement")
    answer = answers[0]
    label, proof, reason = (answer.get(k) for k in ("label", "proof", "reason"))
    if label not in LABELS or not isinstance(proof, str) or not isinstance(reason, str) \
            or not reason.strip():
        return match("needs_human", "badly formed answer or no reason")
    if proof and proof not in numbered:
        return match("needs_human", f"the proof does not exist in the catalog ({label})")
    if label in PROOF_KIND:
        if not proof or proof.split(".")[1][0] != PROOF_KIND[label]:
            return match("needs_human", f"'{label}' without the right kind of proof", proof)
        # a backstop: a real proof normally shares at least one word with the need
        if label == "covered" and not set(words(requirement["text"])) & set(words(numbered[proof])):
            return match("needs_human", "the proof does not look related", proof)
    return match(label, reason.strip(), proof)


def match_requirements(llm: LLMLayer, catalog: Catalog, case_id: str,
                       requirements: list[dict]) -> Result:
    data = json.dumps({"catalog": catalog_view(catalog),
                       "requirements": [{"id": r["id"], "text": r["text"]} for r in requirements]},
                      ensure_ascii=False)
    answers = llm.complete(LLMRequest(
        "matching", "matching", 1, data, {"matches": list}, case_id=case_id,
        max_output_tokens=8000))["matches"]
    numbered = entries(catalog)
    matches = tuple(
        _judge(r, [a for a in answers if isinstance(a, dict) and a.get("req") == r["id"]],
               numbered)
        for r in requirements)
    counts = Counter(m.proof.split(".")[0] for m in matches if m.label in PROOF_KIND)
    if not counts:
        return Result(matches)
    best = max(counts.values())
    leaders = sorted(s for s, n in counts.items() if n == best)
    return Result(matches, leaders[0] if len(leaders) == 1 else "",
                  tuple(leaders) if len(leaders) > 1 else ())
