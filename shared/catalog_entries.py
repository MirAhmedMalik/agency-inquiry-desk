"""Numbered catalog entries, so every claim can point to its proof.

SOL-01.D2 = does it, SOL-01.C1 = can be changed, SOL-01.N1 = needs new work.
"""

from shared.catalog import Catalog

KINDS = {"D": "can_do", "C": "can_change", "N": "needs_new_work"}


def entries(catalog: Catalog) -> dict[str, str]:
    return {f"{s.id}.{letter}{number}": text
            for s in catalog.solutions.values()
            for letter, field in KINDS.items()
            for number, text in enumerate(getattr(s, field), 1)}


def catalog_view(catalog: Catalog) -> list[dict]:
    """What an agent may read: no prices."""
    numbered = entries(catalog)
    return [{"id": s.id, "name": s.name, "description": s.description,
             "entries": {k: v for k, v in numbered.items() if k.startswith(s.id + ".")}}
            for s in catalog.solutions.values()]
