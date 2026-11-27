"""Attachments: only PDFs, PNG/JPEG images, and Word .docx. Nothing is ever run
or opened by another program; they are only read as data.
"""

import io
import logging
import zipfile
from dataclasses import dataclass
from xml.etree import ElementTree

from pypdf import PdfReader

_WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_PDF_ACTIVE = (b"/JavaScript", b"/JS", b"/Launch", b"/EmbeddedFile", b"/OpenAction", b"/XFA")
logging.getLogger("pypdf").setLevel(logging.CRITICAL)


class BadFile(Exception):
    """The file is not allowed. The text says why."""


@dataclass(frozen=True)
class Attachment:
    kind: str           # pdf, image, word
    text: str           # plain text taken from it ("" for images)
    hidden_text: bool = False


def read_attachment(filename: str, data: bytes, limits: dict) -> Attachment:
    if len(data) > limits["max_attachment_bytes"]:
        raise BadFile("file too large")
    extension = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    # the content must match the name: a renamed program is refused
    if extension == "pdf" and data.startswith(b"%PDF-"):
        return _pdf(data, limits)
    if (extension == "png" and data.startswith(b"\x89PNG\r\n\x1a\n")) \
            or (extension in ("jpg", "jpeg") and data.startswith(b"\xff\xd8\xff")):
        return Attachment("image", "")
    if extension == "docx" and data.startswith(b"PK\x03\x04"):
        return _docx(data, limits)
    raise BadFile("file type not allowed or does not match its name")


def _pdf(data: bytes, limits: dict) -> Attachment:
    if any(mark in data for mark in _PDF_ACTIVE):
        raise BadFile("PDF has active or embedded content")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise BadFile("PDF is password protected")
        if len(reader.pages) > limits["max_pdf_pages"]:
            raise BadFile("PDF has too many pages")
        root = reader.trailer["/Root"]
        if any(name in root for name in ("/OpenAction", "/AA")) or "/Names" in root and any(
                name in root["/Names"] for name in ("/JavaScript", "/EmbeddedFiles")):
            raise BadFile("PDF has active or embedded content")
        text = ""
        for page in reader.pages:
            text += (page.extract_text() or "") + "\n"
            if len(text) > limits["max_text_chars"]:
                break
    except BadFile:
        raise
    except Exception:  # a damaged or hostile file must never crash intake
        raise BadFile("PDF cannot be read safely") from None
    return Attachment("pdf", text[:limits["max_text_chars"]])


def _docx(data: bytes, limits: dict) -> Attachment:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) > limits["max_zip_entries"] \
                    or sum(e.file_size for e in entries) > limits["max_unzipped_bytes"]:
                raise BadFile("Word file expands too much")
            if any(part in e.filename.lower() for e in entries
                   for part in ("vbaproject", "activex", "embeddings/")):
                raise BadFile("Word file has macros or embedded objects")
            xml = archive.read("word/document.xml")
        if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml or not xml.lstrip().startswith(b"<?xml"):
            raise BadFile("Word file has unsafe content")
        tree = ElementTree.fromstring(xml)
    except BadFile:
        raise
    except Exception:
        raise BadFile("Word file cannot be read safely") from None
    lines, hidden = [], False
    for paragraph in tree.iter(_WORD + "p"):
        words = []
        for run in paragraph.iter(_WORD + "r"):
            text = "".join(t.text or "" for t in run.iter(_WORD + "t"))
            style = run.find(_WORD + "rPr")
            if style is not None and _is_hidden(style):
                hidden = hidden or bool(text.strip())
            else:
                words.append(text)
        lines.append("".join(words))
    return Attachment("word", "\n".join(lines)[:limits["max_text_chars"]], hidden)


def _is_hidden(style) -> bool:
    if style.find(_WORD + "vanish") is not None:
        return True
    color, size = style.find(_WORD + "color"), style.find(_WORD + "sz")
    return ((color is not None and color.get(_WORD + "val", "").upper() == "FFFFFF")
            or (size is not None and size.get(_WORD + "val", "99") in ("1", "2", "3", "4")))
