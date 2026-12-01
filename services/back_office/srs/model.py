"""The SRS data (10 sections, spec 9) and its two versions.

Every number comes from the checked quote and the price list. The AI supplies only
the words of "why", "test", "plain", assumptions, and questions.
"""

import hashlib
import json
from dataclasses import asdict, dataclass, field

from shared import pricing
from shared.catalog import Catalog
from shared.catalog_entries import entries
from shared.config import _load
from shared.pricing import Quote, expected


@dataclass(frozen=True)
class Gap:
    req: str
    text: str
    priority: str                 # must, nice
    why: str
    test: str
    plain: str
    hours: tuple[float, float, float]
    confidence: str
    evidence: tuple[str, ...]


@dataclass(frozen=True)
class Srs:
    version: int
    business: str
    goal: str
    solution_id: str
    solution_name: str
    covered: tuple[tuple[str, str, str], ...]          # (req, need, what the solution does)
    gaps: tuple[Gap, ...]
    customizations: tuple[tuple[str, str, str], ...]   # (req, need, which setting)
    not_included: tuple[str, ...]
    assumptions: tuple[str, ...]
    open_questions: tuple[str, ...]
    estimate: tuple[tuple[str, int, int, int], ...]    # (line, low, price, high), gaps only
    risks: tuple[str, ...]
    approvals: tuple[str, ...] = field(default=())

    def fingerprint(self) -> str:
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()


def build(catalog: Catalog, quote: Quote, version: int, business: str, goal: str,
          words: dict, risks: list[str], solution_id: str = "") -> Srs:
    """words: {"gaps": {req: {why, test, plain}}, "assumptions": [...], "open_questions": [...]}"""
    pricing.verify(catalog, quote)
    numbered = entries(catalog)
    gaps, covered, custom, refused = [], [], [], []
    for item in quote.items:
        proof = numbered.get(item.proof, "")
        if item.label == "gap":
            w = words["gaps"].get(item.req, {})
            gaps.append(Gap(item.req, item.text, item.kind, w.get("why", ""), w.get("test", ""),
                            w.get("plain", ""), item.hours, item.confidence, item.evidence))
        elif item.label == "covered":
            covered.append((item.req, item.text, proof))
        elif item.label == "configurable":
            custom.append((item.req, item.text, proof))
        else:
            refused.append(f"{item.req}: we cannot do this: {item.text}")
    ids = sorted({i.proof.split(".")[0] for i in quote.items
                  if i.label in ("covered", "configurable")})
    solution_id = solution_id or (ids[0] if ids else "")
    gap_lines = tuple((line.name, line.low, line.price, line.high)
                      for line in quote.options["complete"].lines
                      if line.name in ("New work", "Oversight", "Risk buffer"))
    all_risks = list(risks) + [f"{g.req}: low confidence estimate" for g in gaps
                               if g.confidence == "low"]
    return Srs(version, business, goal, solution_id,
               catalog.get(solution_id).name if solution_id else "", tuple(covered), tuple(gaps),
               tuple(custom),
               tuple(_load("srs.toml")["template"]["not_included"]) + tuple(refused),
               tuple(words.get("assumptions", [])), tuple(words.get("open_questions", [])),
               gap_lines, tuple(all_risks))


def render_technical(srs: Srs, currency: str = "PKR") -> str:
    out = [f"SRS version {srs.version}", "",
           "1. Client and project", f"   Business: {srs.business}", f"   Goal: {srs.goal}", "",
           "2. Existing solution used",
           f"   {srs.solution_id} {srs.solution_name}" if srs.solution_id else "   None"]
    out += [f"   - {r}: {need} (the solution: {proof})" for r, need, proof in srs.covered]
    out += ["", "3. and 4. Gaps and what each must do"]
    for g in srs.gaps:
        out += [f"   {g.req} [{g.priority}] {g.text}", f"      Why: {g.why}",
                f"      Test: {g.test}"]
    out += ["", "5. Customizations (settings only, no new code)"]
    out += [f"   - {r}: {need} ({how})" for r, need, how in srs.customizations] or ["   None"]
    out += ["", "6. Not included"] + [f"   - {x}" for x in srs.not_included]
    out += ["", "7. Assumptions and open questions"]
    out += [f"   Assumption: {a}" for a in srs.assumptions]
    out += [f"   Open question: {q}" for q in srs.open_questions]
    out += ["", "8. Estimate (new work only)"]
    for g in srs.gaps:
        out.append(f"   {g.req}: {g.hours[0]} / {expected(g.hours):.1f} / {g.hours[2]} hours "
                   f"(best / likely / worst), confidence {g.confidence}")
        out += [f"      Evidence: {e}" for e in g.evidence]
    out += [f"   {name}: {currency} {price:,} (range {low:,} to {high:,})"
            for name, low, price, high in srs.estimate]
    out += ["", "9. Risks"] + ([f"   - {r}" for r in srs.risks] or ["   None found"])
    out += ["", "10. Approvals"] + ([f"   - {a}" for a in srs.approvals] or ["   None yet"])
    return "\n".join(out) + "\n"


def render_plain(srs: Srs) -> str:
    """The client's version, made from the same data."""
    out = ["What we understood", f"- {srs.business}", f"- {srs.goal}", ""]
    if srs.solution_id:
        out += ["What we already have for you", f"- {srs.solution_name}"]
        out += [f"- {need}" for _, need, _ in srs.covered] + [""]
    out += ["What we will build new"]
    out += [f"- {g.plain}" for g in srs.gaps] or ["- Nothing new"]
    if srs.customizations:
        out += ["", "What we will change for you"] + [f"- {n}" for _, n, _ in srs.customizations]
    out += ["", "What we will not do"] + [f"- {x}" for x in srs.not_included]
    if srs.open_questions:
        out += ["", "What we still need to know"] + [f"- {q}" for q in srs.open_questions]
    return "\n".join(out) + "\n"


def changed_gaps(old: Srs | None, new: Srs) -> list[str]:
    """The requirement IDs that are new or different (only these are re-checked)."""
    before = {g.req: g for g in old.gaps} if old else {}
    return [g.req for g in new.gaps if before.get(g.req) != g]
