"""Markdown (headings, bullets, numbered lines, paragraphs) to PDF. No key, no network."""
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

JOBS = [("docs/PROPOSAL.md", "docs/PROPOSAL.pdf", "Project proposal: Agency Inquiry Desk"),
        ("docs/LITERATURE_REVIEW.md", "docs/LITERATURE_REVIEW.pdf",
         "Literature review: Agency Inquiry Desk")]


def build(src: str, dst: str, title: str) -> None:
    styles = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=styles["BodyText"], leading=14, spaceAfter=3)
    item = ParagraphStyle("item", parent=body, leftIndent=18, bulletIndent=4)
    story = []
    for raw in Path(src).read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        number = re.match(r"^(\d+)\. (.*)$", line)
        if not line.strip():
            story.append(Spacer(1, 4))
        elif line.startswith("# "):
            story.append(Paragraph(escape(line[2:]), styles["Title"]))
        elif line.startswith("## "):
            story.append(Paragraph(escape(line[3:]), styles["Heading2"]))
        elif line.startswith("- "):
            story.append(Paragraph(escape(line[2:]), item, bulletText="-"))
        elif number:
            story.append(Paragraph(escape(number.group(2)), item, bulletText=number.group(1) + "."))
        else:
            story.append(Paragraph(escape(line), body))
    doc = SimpleDocTemplate(dst, pagesize=A4, title=title, author="Ayan bin Moeen, Mir Ahmed",
                            leftMargin=2.2 * cm, rightMargin=2.2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm)
    doc.build(story)
    print("Wrote", dst)


if __name__ == "__main__":
    for source, target, name in JOBS:
        build(source, target, name)
    sys.exit(0)