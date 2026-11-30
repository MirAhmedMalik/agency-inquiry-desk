"""Risk check 2: the budget against the price. Plain code. Flags only."""

import re

from services.back_office.agents.risk import Flag
from shared.pricing import Quote, settings

_AMOUNT = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(k\b|thousand\b|lakhs?\b|lacs?\b|million\b)?",
                     re.IGNORECASE)
_SCALE = {"k": 1_000, "thousand": 1_000, "lakh": 100_000, "lakhs": 100_000, "lac": 100_000,
          "lacs": 100_000, "million": 1_000_000}


def read_budget(text: str) -> int | None:
    """The largest amount of money named, or None if there is none."""
    if re.search(r"\$|usd|dollar", text, re.IGNORECASE):
        return None  # another currency: a human reads it
    amounts = [float(n.replace(",", "")) * _SCALE.get(unit.lower(), 1)
               for n, unit in _AMOUNT.findall(text)]
    amounts = [a for a in amounts if a >= 1000]
    return int(max(amounts)) if amounts else None


def check_budget(budget_text: str, quote: Quote) -> list[Flag]:
    flags = []
    budget = read_budget(budget_text)
    cheapest = quote.options["basic"].price
    if budget is None:
        flags.append(Flag("budget", "no clear budget in rupees", "rule"))
    elif budget < cheapest * settings()["checks"]["budget_flag_below"]:
        flags.append(Flag("budget", "the budget is far below the cheapest option", "rule"))
    if quote.options["complete"].capped:
        flags.append(Flag("other", "part of the new work has low confidence", "rule"))
    return flags
