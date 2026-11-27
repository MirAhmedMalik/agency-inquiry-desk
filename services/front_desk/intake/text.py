"""Cleaning text: remove hidden content and odd characters, hide secrets and links."""

import re
import unicodedata
from html.parser import HTMLParser
from urllib.parse import urlsplit

_HIDDEN_STYLE = re.compile(
    r"display:none|visibility:hidden|(?<![\w-])opacity:0(?![.\d])|font-size:[01](?![.\d])"
    r"|(?<![\w-])color:(white|#fff(fff)?|rgb\(255,255,255\)|transparent)"
    r"|(?<![\w-])(max-)?(height|width):0(?![.\d])|(left|top|text-indent):-\d{3,}")
_VOID = {"br", "img", "hr", "meta", "input", "link", "area", "base", "col", "embed", "source", "wbr"}
_BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "table", "ul", "ol"}


class _Visible(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.hidden_found, self._open = [], False, []  # (tag, is_hidden)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        style = re.sub(r"\s+", "", (attrs.get("style") or "").lower())
        hidden = (tag in ("script", "style", "head", "template", "title")
                  or "hidden" in attrs or bool(_HIDDEN_STYLE.search(style))
                  or (tag == "font" and (attrs.get("color") or "").lower() in ("white", "#ffffff")))
        if tag in _BLOCK:
            self.parts.append("\n")
        if tag not in _VOID:
            self._open.append((tag, hidden))

    def handle_endtag(self, tag):
        for index in range(len(self._open) - 1, -1, -1):
            if self._open[index][0] == tag:
                del self._open[index:]
                return

    def handle_data(self, data):
        hidden = [tag for tag, is_hidden in self._open if is_hidden]
        if not hidden:
            self.parts.append(data)
        elif data.strip() and not set(hidden) <= {"style", "head", "title"}:
            self.hidden_found = True

    def handle_comment(self, data):
        # comments are always dropped; ones with sentences in them are suspicious
        if len(data.split()) > 3 and not data.lstrip().startswith("[if"):
            self.hidden_found = True


def html_to_text(html: str) -> tuple[str, bool]:
    """Visible text, and whether hidden text was found."""
    parser = _Visible()
    parser.feed(html)
    parser.close()
    return "".join(parser.parts), parser.hidden_found


def strip_odd_characters(text: str) -> tuple[str, bool]:
    """Normalise look-alike characters and remove invisible ones."""
    text = unicodedata.normalize("NFKC", text.replace("\r\n", "\n"))
    kept, invisible = [], 0
    for char in text:
        category = unicodedata.category(char)
        if char in "\n\t" or not category.startswith("C"):
            kept.append(char)
        elif category == "Cf" and char not in "‍﻿­":
            invisible += 1
    return "".join(kept), invisible > 0


_URL = re.compile(r"(?i)\b(?:https?://|ftp://|www\.|javascript:|data:)[^\s<>\"')\]]+")


def remove_links(text: str, shorteners: list[str]) -> tuple[str, bool]:
    """Links are never kept. Returns whether any looked strange."""
    strange = False

    def replace(match):
        nonlocal strange
        url = match.group(0)
        if url.lower().startswith(("javascript:", "data:", "ftp:")):
            strange = True
        else:
            try:
                parts = urlsplit(url if "://" in url else "http://" + url)
                host = (parts.hostname or "").lower()
                if (parts.username or host in shorteners or "xn--" in host
                        or re.fullmatch(r"[\d.]+", host)):
                    strange = True
            except ValueError:
                strange = True
        return "[link removed]"

    return _URL.sub(replace, text), strange


def _luhn(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char) * (2 if index % 2 else 1)
        total += value - 9 if value > 9 else value
    return total % 10 == 0


def hide_sensitive(text: str) -> tuple[str, bool]:
    """Card numbers, passwords, and ID numbers are never kept."""
    found = False

    def card(match):
        nonlocal found
        if _luhn(re.sub(r"\D", "", match.group(0))):
            found = True
            return "[card number hidden]"
        return match.group(0)

    text = re.sub(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)", card, text)
    for pattern, replacement in (
        (r"(?<!\d)\d{5}-\d{7}-\d(?!\d)", "[ID number hidden]"),
        (r"(?i)\b(cnic|passport)( (number|no\.?))?(\s*(is|:|=|#)\s*)[A-Z0-9-]{6,}",
         r"\1 [ID number hidden]"),
        (r"(?i)\b(password|passcode|pin( code)?)(\s*(is|:|=)\s*)\S+", r"\1 [hidden]"),
    ):
        text, count = re.subn(pattern, replacement, text)
        found = found or count > 0
    return text, found


def looks_english(text: str) -> bool:
    """A rough check. The Input Guard judges language again."""
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 20:
        return True
    if sum(c.isascii() for c in letters) / len(letters) < 0.8:
        return False
    words = re.findall(r"[a-z']+", text.lower())
    common = {"the", "a", "an", "i", "we", "my", "our", "to", "and", "of", "for", "is", "are",
              "in", "it", "you", "can", "want", "need", "have", "with", "on", "me", "please", "hello"}
    return len(words) < 12 or sum(w in common for w in words) / len(words) >= 0.12
