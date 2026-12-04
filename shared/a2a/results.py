"""Fixed one-line forms for Back Office results inside A2A messages.

Every line is checked by a pattern in messages.py. Prices are never sent: the
Front Desk rebuilds them with the same price engine and verifies them.
"""

from dataclasses import astuple

from shared.pricing import Item

NONE = ["none"]


def _clean(text, size: int) -> str:
    return " ".join(str(text).replace("|", "/").split())[:size]


def encode_items(items) -> list[str]:
    return ["|".join([i.req, i.kind, i.label, i.proof,
                      ",".join(str(float(h)) for h in i.hours), i.confidence,
                      _clean(";".join(i.evidence), 300), _clean(i.text, 200)]) for i in items]


def decode_items(lines: list[str]) -> list[Item]:
    items = []
    for line in lines:
        req, kind, label, proof, hours, confidence, evidence, text = line.split("|")
        items.append(Item(req, text, kind, label, proof,
                          tuple(float(h) for h in hours.split(",")), confidence,
                          tuple(e for e in evidence.split(";") if e)))
    return items


def encode_rows(rows) -> list[str]:
    """Risk flags or price reviews: their fields joined by '|', or ["none"]."""
    return ["|".join(_clean(v, 250) for v in astuple(r)) for r in rows] or list(NONE)


def decode_rows(lines: list[str], kind) -> list:
    return [] if lines == NONE else [kind(*line.split("|")) for line in lines]