"""The proposal PDF, made by code from the approved template."""

import hashlib
import json
from dataclasses import asdict
from datetime import timedelta
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import ListFlowable, Paragraph, SimpleDocTemplate

from shared import pricing
from shared.catalog import Catalog
from shared.clock import to_pakistan
from shared.config import _load, agency_profile


def content(catalog: Catalog, quote: pricing.Quote, words, made_at) -> list[tuple[str, list[str]]]:
    """(heading, lines). Raises BadPrice if any price is wrong."""
    pricing.verify(catalog, quote)
    template, currency = _load("proposal.toml"), catalog.price("currency")
    sections = [("", [words.intro, template["not_final"]])]
    for key, option in quote.options.items():
        price = (f"Price: {currency} {option.price:,}, and never more than {currency} "
                 f"{option.high:,}. {template['capped_note']}" if option.capped
                 else f"Price: {currency} {option.price:,}. {template['fixed_note']}")
        sections.append((template["option_names"][key],
                         [words.needs[r] for r in option.reqs] + [price]))
    refused = [i.text for i in quote.items if i.label == "not_possible"]
    until = to_pakistan(made_at + timedelta(days=template["valid_days"])).strftime("%d %B %Y")
    sections += [
        ("Time", [template["time_note"]]),
        ("What we assume", template["assumptions"]),
        ("What is not included", template["not_included"]
         + [f"We cannot do this: {t}" for t in refused]),
        ("What we need from you", template["you_provide"]),
        ("Help after delivery", _load("sheet.toml")["support"]),
        ("If you want changes", template["changes"]),
        ("How long this offer lasts", [f"This offer is good until {until}.",
                                       template["ai_line"], template["footer"]])]
    return sections


def fingerprint(sections) -> str:
    return hashlib.sha256(json.dumps(sections).encode()).hexdigest()


def quote_hash(quote: pricing.Quote) -> str:
    return hashlib.sha256(json.dumps(asdict(quote), sort_keys=True).encode()).hexdigest()


def build(sections, path: Path) -> Path:
    styles = getSampleStyleSheet()

    def text(value, style="BodyText"):
        return Paragraph(escape(value), styles[style])

    story = [text(agency_profile()["name"], "Italic"),
             text(_load("proposal.toml")["title"], "Title")]
    for heading, lines in sections:
        if heading:
            story.append(text(heading, "Heading2"))
        story.append(ListFlowable([text(line) for line in lines], bulletType="bullet"))
    path.parent.mkdir(parents=True, exist_ok=True)
    SimpleDocTemplate(str(path), pagesize=A4, title="Offer", invariant=1).build(story)
    return path
