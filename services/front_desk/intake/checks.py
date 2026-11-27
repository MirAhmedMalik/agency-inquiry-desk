"""Turns one raw email into clean text plus flags. Pure code, no database."""

import re
from dataclasses import dataclass, field
from email import message_from_bytes, policy
from email.utils import getaddresses

from services.front_desk.intake.attachments import BadFile, read_attachment
from services.front_desk.intake.text import (
    hide_sensitive, html_to_text, looks_english, remove_links, strip_odd_characters,
)

# Flags that stop an email before any AI sees it.
QUARANTINE = {"sender_not_verified", "hidden_text", "injection_pattern", "bad_attachment",
              "strange_link", "too_large", "unreadable"}


@dataclass
class Email:
    sender: str = ""
    message_id: str = ""
    thread_ids: tuple[str, ...] = ()
    subject: str = ""
    text: str = ""          # the client's new words, cleaned
    new_words: str = ""     # the same, without attachment text
    flags: set[str] = field(default_factory=set)


def _matches(patterns: list[str], text: str) -> bool:
    return any(re.search(p, text, re.IGNORECASE | re.MULTILINE) for p in patterns)


def _sender_verified(message, sender: str, auth_server: str) -> bool:
    """Only the check added by our own mail server counts (the first header)."""
    header = str(message.get("Authentication-Results", ""))
    parts = [p.strip().lower() for p in header.split(";")]
    domain = sender.rsplit("@", 1)[-1]
    return (parts[0] == auth_server.lower() and any(
        re.search(rf"^dmarc=pass\b.*header\.from={re.escape(domain)}(\s|$)", p) for p in parts[1:]))


def _without_quotes(text: str) -> str:
    """The new words only: older quoted messages are cut off."""
    lines = []
    for line in text.split("\n"):
        if re.match(r"(?i)^(on .{5,200} wrote:|-+ ?original message ?-+)\s*$", line.strip()):
            break
        if not line.lstrip().startswith(">"):
            lines.append(line)
    return "\n".join(lines).strip()


def check_email(raw: bytes, config: dict) -> Email:
    limits, patterns = config["limits"], config["patterns"]
    result = Email()
    if len(raw) > limits["max_email_bytes"]:
        result.flags.add("too_large")
        raw = raw[:20_000]  # enough to read who sent it
    try:
        _read(message_from_bytes(raw, policy=policy.default), result, config, limits, patterns)
    except Exception:  # hostile email must never crash intake
        result.flags.add("unreadable")
    return result


def _read(message, result: Email, config: dict, limits: dict, patterns: dict) -> None:
    agency = config["agency"]["address"].lower()
    senders = getaddresses([str(message.get("From", ""))])
    result.sender = senders[0][1].strip().lower() if senders else ""
    result.message_id = str(message.get("Message-ID", "")).strip()[:300]
    references = f"{message.get('In-Reply-To', '')} {message.get('References', '')}"
    result.thread_ids = tuple(re.findall(r"<[^<>\s]{1,300}>", references))[-30:]

    if len(senders) != 1 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", result.sender):
        result.flags.add("sender_not_verified")
    elif not _sender_verified(message, result.sender, config["agency"]["auth_server"]):
        result.flags.add("sender_not_verified")
    if result.sender == agency:
        result.flags.add("own_address")
    others = {a.lower() for _, a in getaddresses(
        [str(v) for h in ("To", "Cc") for v in message.get_all(h, [])]) if a}
    if others - {agency, result.sender}:
        result.flags.add("extra_people")
    reply_to = getaddresses([str(message.get("Reply-To", ""))])
    if reply_to and reply_to[0][1] and reply_to[0][1].lower() != result.sender:
        result.flags.add("different_reply_to")

    subject = str(message.get("Subject", ""))[:300]
    local = result.sender.split("@")[0]
    if local in ("mailer-daemon", "postmaster") or message.get_content_type() == "multipart/report":
        result.flags.add("bounce")
    if (str(message.get("Auto-Submitted", "no")).lower() != "no"
            or str(message.get("Precedence", "")).lower() in ("bulk", "auto_reply", "list", "junk")
            or message.get("X-Autoreply") or _matches(patterns["auto_reply_subject"], subject)):
        result.flags.add("auto_reply")

    plain, html, files = [], [], []
    for part in message.walk():
        if part.is_multipart():
            continue
        name = part.get_filename()
        if name is None and part.get_content_disposition() != "attachment" \
                and part.get_content_type() in ("text/plain", "text/html"):
            (plain if part.get_content_type() == "text/plain" else html).append(part.get_content())
        else:
            files.append((name or "", part.get_payload(decode=True) or b""))

    html_text = ""
    for page in html:
        visible, hidden = html_to_text(page[:500_000])
        html_text += visible
        if hidden:
            result.flags.add("hidden_text")
    body = "\n".join(plain).strip() or html_text

    attached = []
    if len(files) > limits["max_attachments"]:
        result.flags.add("bad_attachment")
    for name, data in files[:limits["max_attachments"]]:
        try:
            item = read_attachment(name, data, limits)
        except BadFile:
            result.flags.add("bad_attachment")
            continue
        if item.hidden_text:
            result.flags.add("hidden_text")
        if item.text.strip():
            attached.append(item.text)

    def clean(value: str) -> str:
        value, invisible = strip_odd_characters(value)
        if invisible:
            result.flags.add("hidden_text")
        # attacks are looked for everywhere, including quotes and file names
        if _matches(patterns["injection"], re.sub(r"[ \t\n]+", " ", value)):
            result.flags.add("injection_pattern")
        value, strange = remove_links(value, patterns["shortener_hosts"])
        if strange:
            result.flags.add("strange_link")
        value, sensitive = hide_sensitive(value)
        if sensitive:
            result.flags.add("sensitive_data_hidden")
        return value

    result.subject = clean(subject)
    clean(" ".join([senders[0][0] if senders else "", *(n for n, _ in files), html_text]))
    whole = clean(body)
    result.new_words = _without_quotes(whole)
    extra = [f"[from an attached file]\n{clean(t)}" for t in attached]
    result.text = "\n\n".join([result.new_words, *extra]).strip()
    if len(result.text) > limits["max_text_chars"]:
        result.flags.add("too_large")
        result.text = result.text[:limits["max_text_chars"]]

    for flag, key in (("stop_request", "stop"), ("wants_human", "human"),
                      ("under_18", "under_18"), ("consent", "consent")):
        if _matches(patterns[key], result.new_words):
            result.flags.add(flag)
    if not result.text and not files:
        result.flags.add("empty")
    elif not looks_english(result.new_words):
        result.flags.add("not_english")
