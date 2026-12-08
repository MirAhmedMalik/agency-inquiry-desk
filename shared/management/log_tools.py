"""Using the audit log (spec 20): search, plain words, explain, step through, export.
It only works on rows that audit.read already returned (personal details were hidden when they
were written). The log keeps who did what and why, not the agent's full input. Plain code, no LLM."""

import json
import re

PLAIN = {
    "email.in": "an email came in", "email.sent": "an email was sent",
    "approval.request": "waiting for a person to approve", "approval.decide": "a person decided",
    "approval.use_token": "an approval was used", "llm.call": "the AI was asked",
    "llm.cache": "a saved AI answer was used", "llm.paused": "AI calls were paused",
    "permission": "a permission check", "login": "a staff login",
    "client_code.check": "the client's code was checked", "client_code.sent": "a code was sent to the client",
    "srs.state": "the requirements document moved on", "srs.submit": "a requirements document was written",
    "handoff.repo": "a private repository was made", "handoff.file": "a file was added to the repository",
    "handoff.issue": "a task was created", "handoff.event": "a calendar event was created",
    "handoff.run": "the handoff ran", "watchdog.trigger": "the Watchdog raised an alarm",
    "mode.set": "the system mode was changed", "alert.ack": "an alert was marked seen",
    "casefile.save": "what we know about the client was saved", "match": "solutions were matched",
    "risk.check1": "a risk check ran", "a2a.receive": "a message arrived from the other service",
    "client_data.erase": "a client's data was deleted", "retention.erase": "expired data was deleted",
    "retention.mail": "old raw emails were deleted", "blocklist.add": "a sender was blocked",
    "audit.view": "someone looked at the log",
}
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def plain(action) -> str:
    action = str(action)
    return PLAIN.get(action) or action.replace("_", " ").replace(".", ": ")


def _date(text: str, label: str) -> str:
    text = (text or "").strip()
    if text and not DATE.match(text):
        raise ValueError(f"write the {label} date as 2026-12-01")
    return text


def search(rows, agent: str = "", event: str = "", start: str = "", end: str = ""):
    """Rows whose actor contains agent, whose action (raw or plain words) contains event,
    and whose day is inside the date range."""
    agent, event = (agent or "").strip().lower(), (event or "").strip().lower()
    start, end = _date(start, "from"), _date(end, "to")
    found = []
    for row in rows:
        if agent and agent not in str(row["actor"]).lower():
            continue
        if event and event not in f'{row["action"]} {plain(row["action"])}'.lower():
            continue
        day = str(row["at"])[:10]
        if (start and day < start) or (end and day > end):
            continue
        found.append(row)
    return found


def problem(row) -> bool:
    result = str(row["result"]).lower()
    return result in ("deny", "denied", "failed") or "error" in result or "needs human" in result


def pretty(text) -> str:
    try:
        return json.dumps(json.loads(text), indent=2, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(text)


def explain(rows, seq: int) -> dict:
    """One record and the (up to) five records just before it in the same case."""
    row = next((r for r in rows if r["seq"] == seq), None)
    if row is None:
        raise ValueError("no such record")
    same = [r for r in rows if r["seq"] < seq and r["case_id"] == row["case_id"]]
    return {"row": row, "before": same[-5:]}


def export_json(rows) -> str:
    return json.dumps(list(rows), indent=2, ensure_ascii=False)