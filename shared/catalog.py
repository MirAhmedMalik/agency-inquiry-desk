"""The Solution Catalog, price list, and past projects. Read-only: this module has
no way to change them, so no agent can.
"""

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from shared.settings import ROOT

DATA = ROOT / "data"


@dataclass(frozen=True)
class Solution:
    id: str
    name: str
    description: str
    can_do: tuple[str, ...]
    can_change: tuple[str, ...]
    needs_new_work: tuple[str, ...]
    search_words: str
    screens: tuple[str, ...]


@dataclass(frozen=True)
class PastProject:
    id: str
    solution: str
    work: str
    hours: int


def _read(path: Path) -> dict:
    return tomllib.loads(path.read_text(encoding="utf-8"))


class Catalog:
    def __init__(self, folder: Path = DATA):
        self.solutions = {
            s["id"]: Solution(**{k: tuple(v) if isinstance(v, list) else v for k, v in s.items()})
            for s in _read(folder / "catalog" / "solutions.toml")["solution"]}
        self._prices = _read(folder / "pricing.toml")
        self.past_projects = tuple(
            PastProject(**p) for p in _read(folder / "past_projects.toml")["project"])
        self._validate()

    def _validate(self) -> None:
        """Broken data stops everything here, before any agent can use it."""
        if set(self._prices["base"]) != set(self.solutions):
            raise ValueError("every solution needs exactly one price")
        for solution in self.solutions.values():
            if not re.fullmatch(r"SOL-\d{2}", solution.id) or not all(
                    getattr(solution, f) for f in solution.__dataclass_fields__):
                raise ValueError(f"solution {solution.id} has a bad or empty field")
        ids = [p.id for p in self.past_projects]
        if len(set(ids)) != len(ids) or any(
                p.solution not in self.solutions or p.hours <= 0 for p in self.past_projects):
            raise ValueError("bad past project data")
        if not 10 <= self._prices["oversight_percent"] <= 15 \
                or not 10 <= self._prices["risk_buffer_percent"] <= 20:
            raise ValueError("oversight or risk buffer is outside the allowed range")

    def get(self, solution_id: str) -> Solution:
        """An unknown ID raises KeyError: there is no proof for it."""
        return self.solutions[solution_id]

    def price(self, key: str) -> int:
        return self._prices[key]

    def configuration_prices(self) -> dict[str, int]:
        return dict(self._prices["configuration"])

    def price_range(self, solution_id: str) -> tuple[int, int]:
        """From the base price up to the base price plus every settings change."""
        base = self._prices["base"][solution_id]
        return base, base + sum(self._prices["configuration"].values())
