"""Making and checking signed messages.

On the wire: {"signed": "<JSON text>", "signature": "<base64>"}. The signature
covers the exact text, so nothing can change on the way.
"""

import base64
import json
import re
import uuid
from datetime import datetime, timedelta

from cryptography.exceptions import InvalidSignature

from shared.a2a.messages import CASE_ID, TYPES, VERSION, Rejected, check_body
from shared.clock import Clock

LIFETIME = timedelta(minutes=10)
CLOCK_SLACK = timedelta(seconds=60)
MAX_SIZE = 64_000
KEYS = {"version", "type", "sender", "recipient", "case_id", "id", "created", "expires", "body"}


def sign_text(private_key, signed: str) -> dict:
    signature = base64.b64encode(private_key.sign(signed.encode("utf-8"))).decode("ascii")
    return {"signed": signed, "signature": signature}


def seal(private_key, *, message_type: str, sender: str, recipient: str, case_id: str,
         body: dict, clock: Clock | None = None) -> dict:
    now = (clock or Clock()).now()
    content = {
        "version": VERSION, "type": message_type, "sender": sender, "recipient": recipient,
        "case_id": case_id, "id": uuid.uuid4().hex, "created": now.isoformat(),
        "expires": (now + LIFETIME).isoformat(), "body": body,
    }
    return sign_text(private_key, json.dumps(content, ensure_ascii=False))


def open_message(wire, *, me: str, public_keys: dict, clock: Clock) -> dict:
    """Return the message content, or raise Rejected."""
    if not isinstance(wire, dict) or set(wire) != {"signed", "signature"} \
            or not all(isinstance(v, str) for v in wire.values()):
        raise Rejected("not a signed message")
    if len(wire["signed"]) > MAX_SIZE or len(wire["signature"]) > 200:
        raise Rejected("message too large")
    try:
        content = json.loads(wire["signed"])
        sender_key = public_keys[content["sender"]]
        sender_key.verify(base64.b64decode(wire["signature"], validate=True),
                          wire["signed"].encode("utf-8"))
    except (ValueError, KeyError, TypeError, RecursionError):
        raise Rejected("unreadable message or unknown sender") from None
    except InvalidSignature:
        raise Rejected("bad signature") from None

    if set(content) != KEYS:
        raise Rejected("message has missing or extra fields")
    if content["version"] != VERSION:
        raise Rejected("wrong version")
    kind = TYPES.get(content["type"]) if isinstance(content["type"], str) else None
    if kind is None:
        raise Rejected("unknown message type")
    if content["sender"] != kind.sender or content["recipient"] != me or me not in kind.recipients:
        raise Rejected("this sender may not send this type to this service")
    if not isinstance(content["case_id"], str) or not CASE_ID.fullmatch(content["case_id"]):
        raise Rejected("bad case number")
    if not isinstance(content["id"], str) or not re.fullmatch(r"[0-9a-f]{32}", content["id"]):
        raise Rejected("bad message ID")
    try:
        created = datetime.fromisoformat(content["created"])
        expires = datetime.fromisoformat(content["expires"])
        now = clock.now()
        if expires - created > LIFETIME or created > now + CLOCK_SLACK:
            raise Rejected("bad message times")
        if now >= expires:
            raise Rejected("message expired")
    except (ValueError, TypeError):
        raise Rejected("bad message times") from None
    check_body(content["type"], content["body"])
    return content
