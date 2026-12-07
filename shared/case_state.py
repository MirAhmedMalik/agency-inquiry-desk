"""Case states (spec 5.4): the 16 words, worked out from tables that already exist.

On hold, Declined, Cancelled and Closed are set with a reason (a human, or the watchdog).
The Front Desk and the Back Office have separate databases, so derive() takes plain facts."""

from datetime import datetime, timezone

from shared.database import connect

STATES = ("New", "Discovery", "Demo", "Matching", "Proposal", "Waiting for client", "SRS drafting",
          "Approval", "QA", "Ops review", "Ready for handoff", "Handed off", "On hold", "Declined",
          "Cancelled", "Closed")
MARKED = ("On hold", "Declined", "Cancelled", "Closed")
TERMINAL = ("Declined", "Cancelled", "Closed")
SRS_STATES = {"drafting": "SRS drafting", "internal_approval": "Approval",
              "client_approval": "Approval", "needs_owner": "Approval", "qa": "QA",
              "ops": "Ops review", "ready": "Ready for handoff", "handed_off": "Handed off",
              "closed": "Closed"}
MARKS = ("CREATE TABLE IF NOT EXISTS case_marks (id INTEGER PRIMARY KEY, case_id TEXT NOT NULL,"
         " state TEXT NOT NULL, reason TEXT NOT NULL, at TEXT NOT NULL)")
LINKS = ("CREATE TABLE IF NOT EXISTS case_links (case_id TEXT PRIMARY KEY,"
         " old_case_id TEXT NOT NULL)")


def _has(db, table: str) -> bool:
    return db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                      (table,)).fetchone() is not None


def _latest(db, case_id: str):
    row = db.execute("SELECT state FROM case_marks WHERE case_id = ? ORDER BY id DESC LIMIT 1",
                     (case_id,)).fetchone()
    return row[0] if row else None


def mark(db_path, case_id: str, state: str, reason: str, at: str | None = None) -> None:
    """Append-only. A reason is always required. Declined, Cancelled, Closed are final."""
    if state not in MARKED:
        raise ValueError(f"state must be one of {MARKED}")
    if not reason or not reason.strip():
        raise ValueError("a reason is required")
    with connect(db_path) as db:
        db.execute(MARKS)
        if _latest(db, case_id) in TERMINAL:
            raise ValueError("this case is already finished")
        db.execute("INSERT INTO case_marks (case_id, state, reason, at) VALUES (?, ?, ?, ?)",
                   (case_id, state, reason.strip(), at or datetime.now(timezone.utc).isoformat()))


def release(db_path, case_id: str, reason: str, at: str | None = None) -> None:
    """Take a case off hold (only a case that is On hold)."""
    if not reason or not reason.strip():
        raise ValueError("a reason is required")
    with connect(db_path) as db:
        db.execute(MARKS)
        if _latest(db, case_id) != "On hold":
            raise ValueError("the case is not on hold")
        db.execute("INSERT INTO case_marks (case_id, state, reason, at) VALUES (?, ?, ?, ?)",
                   (case_id, "Released", reason.strip(), at or datetime.now(timezone.utc).isoformat()))


def current_mark(db_path, case_id: str):
    with connect(db_path) as db:
        if not _has(db, "case_marks"):
            return None
        latest = _latest(db, case_id)
    return latest if latest in MARKED else None


def link_cases(db_path, new_case: str, old_case: str) -> None:
    """A repeat client gets a NEW case linked to the old one."""
    if new_case == old_case:
        raise ValueError("a case cannot be linked to itself")
    with connect(db_path) as db:
        db.execute(LINKS)
        db.execute("INSERT OR IGNORE INTO case_links VALUES (?, ?)", (new_case, old_case))


def front_facts(db_path, case_id: str) -> dict:
    """Facts from the Front Desk database. Tables that do not exist yet count as empty."""
    facts = {"discovery": None, "brief": False, "offer": False, "accepted": False}
    with connect(db_path) as db:
        if _has(db, "discovery"):
            row = db.execute("SELECT status FROM discovery WHERE case_id = ?", (case_id,)).fetchone()
            facts["discovery"] = row[0] if row else None
        for key, table in (("brief", "briefs"), ("offer", "offers"), ("accepted", "accepted")):
            if _has(db, table):
                facts[key] = db.execute(f"SELECT 1 FROM {table} WHERE case_id = ?",
                                        (case_id,)).fetchone() is not None
    return facts


def back_state(db_path, case_id: str) -> str:
    """The SRS flow state from the Back Office database ("none" if there is no SRS yet)."""
    with connect(db_path) as db:
        if not _has(db, "srs_flow"):
            return "none"
        row = db.execute("SELECT state FROM srs_flow WHERE case_id = ?", (case_id,)).fetchone()
    return row[0] if row else "none"


def derive(front: dict, srs_state: str = "none", marked: str | None = None) -> str:
    if marked:
        return marked
    if srs_state in SRS_STATES:
        return SRS_STATES[srs_state]
    if front.get("accepted"):
        return "SRS drafting"
    if front.get("offer"):
        return "Waiting for client" if front.get("offer_sent") else "Proposal"
    if front.get("demo"):
        return "Demo"
    if front.get("brief") or front.get("discovery") == "confirmed":
        return "Matching"
    if front.get("discovery"):
        return "Discovery"
    return "New"


def reminder_step(days_silent: int):
    """Client goes silent (spec 5.5): reminders on day 3 and 7, On hold after day 14."""
    if days_silent > 14:
        return "on_hold"
    if days_silent >= 7:
        return "reminder_7"
    if days_silent >= 3:
        return "reminder_3"
    return None