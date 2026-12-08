"""The ONE price engine. Plain code: no AI sets or changes any number.

A quote is built from the price list and the hour estimates, and verify() builds
it again from the same inputs: any other number is blocked.
"""

from dataclasses import dataclass, field

from shared.catalog import Catalog
from shared.config import _load


class BadPrice(Exception):
    """A price does not match the price list or the estimate. It is blocked."""


@dataclass(frozen=True)
class Item:
    """One matched requirement. For new work, the hour estimate comes with it."""

    req: str
    text: str
    kind: str        # must, nice
    label: str       # covered, configurable, gap, not_possible
    proof: str = ""
    hours: tuple[float, float, float] = (0, 0, 0)  # best, likely, worst
    confidence: str = ""                           # high, medium, low
    evidence: tuple[str, ...] = ()


@dataclass(frozen=True)
class Line:
    name: str
    low: int
    price: int
    high: int


@dataclass(frozen=True)
class Option:
    key: str                  # basic, standard, complete
    reqs: tuple[str, ...]
    lines: tuple[Line, ...]
    low: int
    price: int
    high: int                 # for capped work this is the cap
    capped: bool


@dataclass(frozen=True)
class Quote:
    items: tuple[Item, ...]
    options: dict[str, Option] = field(default_factory=dict)

    def amounts(self) -> set[int]:
        """The only amounts that may appear in anything sent to a client."""
        return {n for o in self.options.values() for n in (o.price, o.high)}


def _round(amount: float) -> int:
    return int(round(amount / 100.0)) * 100


def expected(hours: tuple[float, float, float]) -> float:
    best, likely, worst = hours
    return (best + 4 * likely + worst) / 6


def configuration_type(text: str) -> str:
    lowered = text.lower()
    if "language" in lowered:
        return "extra_language"
    if "logo" in lowered or "color" in lowered or "colour" in lowered:
        return "logo_and_colors"
    return "menu_or_item_setup"


def _option(catalog: Catalog, key: str, items: list[Item]) -> Option:
    lines = []
    solutions = sorted({i.proof.split(".")[0] for i in items
                        if i.label in ("covered", "configurable")})
    for solution_id in solutions:
        base = catalog.price_range(solution_id)[0]
        lines.append(Line(f"Ready solution {solution_id}", base, base, base))
    prices = catalog.configuration_prices()
    for name in sorted({configuration_type(i.text) for i in items if i.label == "configurable"}):
        lines.append(Line(f"Settings: {name}", prices[name], prices[name], prices[name]))
    gaps = [i for i in items if i.label == "gap"]
    capped = any(i.confidence == "low" for i in gaps)
    if gaps:
        rate = catalog.price("hourly_rate")
        work = [sum(i.hours[0] for i in gaps) * rate,
                sum(expected(i.hours) for i in gaps) * rate,
                sum(i.hours[2] for i in gaps) * rate]
        lines.append(Line("New work", *map(_round, work)))
        for name, percent in (("Oversight", catalog.price("oversight_percent")),
                              ("Risk buffer", catalog.price("risk_buffer_percent"))):
            lines.append(Line(name, *(_round(w * percent / 100) for w in work)))
    return Option(key, tuple(i.req for i in items), tuple(lines),
                  sum(x.low for x in lines), sum(x.price for x in lines),
                  sum(x.high for x in lines), capped)


def build_quote(catalog: Catalog, items: list[Item]) -> Quote:
    if any(i.label not in ("covered", "configurable", "gap", "not_possible") for i in items):
        raise BadPrice("a need is still unclear: a human must decide it before pricing")
    for item in items:
        if item.label in ("covered", "configurable"):
            catalog.get(item.proof.split(".")[0])
        if item.label == "gap" and not (0 < item.hours[0] <= item.hours[1] <= item.hours[2]
                                        and item.confidence in ("high", "medium", "low")):
            raise BadPrice(f"{item.req}: new work needs a proper hour estimate")
    doable = [i for i in items if i.label != "not_possible"]
    if not any(i.kind == "must" for i in doable):
        raise BadPrice("there is nothing we can offer as a must-have")
    musts = [i for i in doable if i.kind == "must"]
    # basic is a first phase: the must-haves that need no new work (all must-haves if there are none),
    # so the three options still differ when every need is a must-have
    groups = {
        "basic": [i for i in musts if i.label != "gap"] or musts,
        "standard": [i for i in doable if i.kind == "must" or i.label != "gap"],
        "complete": doable,
    }
    return Quote(tuple(items), {k: _option(catalog, k, v) for k, v in groups.items()})


def verify(catalog: Catalog, quote: Quote) -> None:
    if quote != build_quote(catalog, list(quote.items)):
        raise BadPrice("the quote does not match the price list")


def settings() -> dict:
    return _load("estimate.toml")
