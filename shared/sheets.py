"""Builds a solution sheet PDF from the catalog and the fixed template.

No AI is involved. The words are locked: if they change, the sheet is not built
until a person locks them again.
"""

import hashlib
import json
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (KeepTogether, ListFlowable, Paragraph, SimpleDocTemplate, Spacer,
                                Table)

from shared import plain_words
from shared.catalog import DATA, Catalog
from shared.config import _load, agency_profile

LOCK_FILE = DATA / "catalog" / "sheets.lock.json"
SECTIONS = ("What it is", "What you can change", "What we do for you", "What it costs",
            "What happens next")


class SheetError(Exception):
    """The sheet failed a check, so it is not built."""


def content(catalog: Catalog, solution_id: str) -> dict[str, list[str]]:
    """The words of one sheet, section by section."""
    solution, template = catalog.get(solution_id), _load("sheet.toml")
    low, high = catalog.price_range(solution_id)
    currency = catalog.price("currency")
    return dict(zip(SECTIONS, (
        [solution.description, *solution.can_do],
        list(solution.can_change),
        template["support"],
        [f"From {currency} {low:,} to {currency} {high:,}.", template["price_note"]],
        template["next_steps"])))


def fingerprint(catalog: Catalog, solution_id: str) -> str:
    solution, template = catalog.get(solution_id), _load("sheet.toml")
    data = [solution.name, content(catalog, solution_id), solution.screens, template]
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def check(catalog: Catalog, solution_id: str) -> list[str]:
    sections = content(catalog, solution_id)
    found = [f"section '{name}' is empty" for name in SECTIONS if not sections.get(name)]
    template = _load("sheet.toml")
    lines = [line for part in sections.values() for line in part]
    return found + plain_words.problems(lines + [template["screen_note"], template["footer"]])


def lock_all(catalog: Catalog, lock_file: Path = LOCK_FILE) -> None:
    """Run by a person after reading the sheets."""
    lock_file.write_text(json.dumps(
        {i: fingerprint(catalog, i) for i in sorted(catalog.solutions)}, indent=2) + "\n",
        encoding="utf-8")


def build(catalog: Catalog, solution_id: str, folder: Path,
          lock_file: Path = LOCK_FILE) -> Path:
    found = check(catalog, solution_id)
    if found:
        raise SheetError("; ".join(found))
    locked = json.loads(lock_file.read_text(encoding="utf-8"))
    if locked.get(solution_id) != fingerprint(catalog, solution_id):
        raise SheetError(f"the words of {solution_id} changed after they were locked")

    solution, template = catalog.get(solution_id), _load("sheet.toml")
    styles = getSampleStyleSheet()

    def text(value, style="BodyText"):
        return Paragraph(escape(value), styles[style])

    story = [text(agency_profile()["name"], "Italic"), text(solution.name, "Title")]
    for title, lines in content(catalog, solution_id).items():
        story.append(text(title, "Heading2"))
        story.append(ListFlowable([text(line) for line in lines], bulletType="bullet"))
    # simple mock screens, drawn by code
    boxes = [[text(name, "Heading4") for name in solution.screens]]
    boxes += [[""] * len(solution.screens) for _ in range(3)]
    styles_list = [("BOX", (i, 0), (i, -1), 1, colors.grey) for i in range(len(solution.screens))]
    styles_list += [("BACKGROUND", (0, r), (-1, r), colors.HexColor("#E3E3E3")) for r in (1, 2, 3)]
    styles_list += [("LINEABOVE", (0, r), (-1, r), 6, colors.white) for r in (1, 2, 3)]
    story += [Spacer(1, 12), KeepTogether(Table(boxes, colWidths=[150] * len(solution.screens),
                                                rowHeights=[None, 22, 22, 22], style=styles_list)),
        text(template["screen_note"], "Italic"), text(template["footer"], "Italic")]

    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{solution_id}.pdf"
    # invariant=1: the same words always give the same file
    SimpleDocTemplate(str(path), pagesize=A4, title=solution.name, topMargin=36,
                      bottomMargin=36, invariant=1).build(story)
    return path
