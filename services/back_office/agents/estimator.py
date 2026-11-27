"""Estimator: hours for new work only, from similar past projects, with evidence.

It uses no AI: retrieval and arithmetic are done by code, so the numbers cannot
be argued or tricked into changing.
"""

import re
from dataclasses import dataclass, replace
from statistics import mean, median

from shared.catalog import Catalog, PastProject
from shared.pricing import Item, expected, settings
from shared.search import past_project_index


@dataclass(frozen=True)
class Review:
    """Why a human must look. "block" stops the price; "review" asks for a look."""

    level: str
    reason: str


def estimate_item(catalog: Catalog, item: Item,
                  projects: tuple[PastProject, ...] | None = None) -> Item:
    rules = settings()["hours"]
    projects = catalog.past_projects if projects is None else projects
    index = past_project_index(projects)
    hits = index.search(item.text, limit=rules["similar_projects"])
    by_id = {p.id: p for p in projects}
    if hits:
        # keep only matches close to the best one
        close = [h for h in hits if h.score >= 0.5 * hits[0].score]
        similar = [by_id[h.id] for h in close]
        hours = [p.hours for p in similar]
        confidence = "high" if len(similar) >= 2 or close[0].shared_words >= 4 else "medium"
        spread = (min(hours) * rules["best_factor"], mean(hours),
                  max(hours) * rules["worst_factor"])
        evidence = tuple(f"similar to {p.id} ({p.work}), which took {p.hours} hours"
                         for p in similar)
    else:
        typical = median(p.hours for p in projects)
        confidence = "low"
        spread = (typical * rules["low_confidence_best"], typical,
                  typical * rules["low_confidence_worst"])
        evidence = ("no similar past project: a human must check this",)
    return replace(item, hours=tuple(round(h, 1) for h in spread),
                   confidence=confidence, evidence=evidence)


def estimate(catalog: Catalog, items: list[Item]) -> list[Item]:
    return [estimate_item(catalog, i) if i.label == "gap" else i for i in items]


def review(catalog: Catalog, items: list[Item]) -> list[Review]:
    """The checks before a price goes out (spec 10.4)."""
    rules, found = settings()["checks"], []
    gaps = [i for i in items if i.label == "gap"]
    by_id = {p.id: p for p in catalog.past_projects}
    for item in gaps:
        if item.confidence == "low":
            found.append(Review("review", f"{item.req}: low confidence"))
            continue
        hours = [by_id[m.group(0)].hours for e in item.evidence
                 if (m := re.search(r"PP-\d+", e)) and m.group(0) in by_id]
        likely = expected(item.hours)
        if not hours or likely < min(hours) * rules["block_below_similar"] \
                or likely > max(hours) * rules["block_above_similar"]:
            found.append(Review("block", f"{item.req}: hours are far from similar projects"))
    if gaps:
        simple = len(gaps) * mean(p.hours for p in catalog.past_projects)
        ratio = sum(expected(i.hours) for i in gaps) / simple
        if not rules["size_formula_low"] <= ratio <= rules["size_formula_high"]:
            found.append(Review("review", f"the simple size formula differs ({ratio:.2f} times)"))
    if len({i.proof.split(".")[0] for i in items
            if i.label in ("covered", "configurable")}) > 1:
        found.append(Review("review", "more than one ready solution is priced"))
    return found


def leave_one_out(catalog: Catalog) -> float:
    """Average error in percent when each past project is estimated without itself."""
    errors = []
    for project in catalog.past_projects:
        others = tuple(p for p in catalog.past_projects if p.id != project.id)
        guess = estimate_item(catalog, Item("R1", project.work, "must", "gap"), others)
        errors.append(abs(expected(guess.hours) - project.hours) / project.hours * 100)
    return mean(errors)
