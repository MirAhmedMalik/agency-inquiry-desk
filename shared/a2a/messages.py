"""The fixed message types (spec 14.1). Anything not listed here is rejected."""

import re
from dataclasses import dataclass

VERSION = "1"
FRONT, BACK, MANAGEMENT = "front_desk", "back_office", "management"
CASE_ID = re.compile(r"C-[0-9]{1,10}")
SHORT_ID = r"[A-Za-z0-9_-]{1,64}"


class Rejected(Exception):
    """The message is not allowed. The text says why and holds no message content."""


@dataclass(frozen=True)
class Text:
    max_length: int
    pattern: str | None = None

    def check(self, value) -> bool:
        if not isinstance(value, str) or not 0 < len(value) <= self.max_length:
            return False
        if any(ord(c) < 32 and c not in "\n\t" for c in value):
            return False
        return self.pattern is None or re.fullmatch(self.pattern, value) is not None


@dataclass(frozen=True)
class TextList:
    max_items: int
    max_length: int
    pattern: str | None = None  # every item must match it

    def check(self, value) -> bool:
        item = Text(self.max_length, self.pattern)
        return (isinstance(value, list) and 0 < len(value) <= self.max_items
                and all(item.check(v) for v in value))


@dataclass(frozen=True)
class Number:
    low: int
    high: int

    def check(self, value) -> bool:
        return type(value) is int and self.low <= value <= self.high


def one_of(*words) -> Text:
    return Text(max(map(len, words)), "|".join(words))


@dataclass(frozen=True)
class MessageType:
    sender: str
    recipients: tuple[str, ...]
    fields: dict


def _type(sender, *recipients, **fields):
    return MessageType(sender, recipients, fields)


# Back Office results, one checked line each (shared/a2a/results.py). Prices are never
# sent: the Front Desk rebuilds them with the same price engine (Change Log 5 Dec 2026).
ITEM = (r"R[0-9]{1,2}\|(must|nice)\|(covered|configurable|gap|not_possible)\|[A-Za-z0-9._-]{0,40}"
        r"\|[0-9]+(\.[0-9]+)?,[0-9]+(\.[0-9]+)?,[0-9]+(\.[0-9]+)?\|(high|medium|low)?"
        r"\|[^|\n]{0,300}\|[^|\n]{1,200}")
FLAG = r"[^|\n]{1,40}\|[^|\n]{0,250}\|[^|\n]{0,40}|none"
REVIEW = r"(block|review)\|[^|\n]{0,280}|none"
TYPES = {
    "new_case_brief": _type(FRONT, BACK, summary=Text(2000), needs=TextList(20, 300),
                            brief_version=Number(1, 999)),
    "matching_result": _type(BACK, FRONT, solution=Text(6, r"SOL-[0-9]{2}|none"),
                             items=TextList(40, 600, ITEM), flags=TextList(20, 340, FLAG),
                             reviews=TextList(10, 300, REVIEW)),
    "offer_accepted": _type(FRONT, BACK, offer_version=Number(1, 999)),
    "srs_plain": _type(BACK, FRONT, srs_version=Number(1, 999), lines=TextList(60, 300)),
    "srs_client_approved": _type(FRONT, BACK, srs_version=Number(1, 999)),
    "change_quote": _type(BACK, FRONT, change=Number(1, 99999),
                          solution=Text(6, r"SOL-[0-9]{2}|none"),
                          items=TextList(40, 600, ITEM), flags=TextList(20, 340, FLAG),
                          reviews=TextList(10, 300, REVIEW)),
    "srs_ready": _type(BACK, FRONT, document_id=Text(64, SHORT_ID), srs_version=Number(1, 999)),
    "client_question": _type(BACK, FRONT, question_id=Text(64, SHORT_ID), question=Text(500)),
    "client_answer": _type(FRONT, BACK, question_id=Text(64, SHORT_ID), answer=Text(2000)),
    "approval_result": _type(
        FRONT, BACK, item=Text(64, SHORT_ID), item_version=Number(1, 999),
        decision=one_of("approved", "rejected"), approval_token=Text(512, r"[A-Za-z0-9._-]+")),
    "change_request": _type(FRONT, BACK, description=Text(2000)),
    "stop_case": _type(MANAGEMENT, FRONT, BACK, action=one_of("stop", "pause"), reason=Text(300)),
}


def check_body(message_type: str, body) -> None:
    fields = TYPES[message_type].fields
    if not isinstance(body, dict) or set(body) != set(fields):
        raise Rejected("body has missing or extra fields")
    for name, rule in fields.items():
        if not rule.check(body[name]):
            raise Rejected(f"field '{name}' breaks its rule")
