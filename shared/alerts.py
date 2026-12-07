"""One place to tell staff that something needs a human (shows on the dashboard Alerts table)."""

import sqlite3
from datetime import datetime, timezone

from shared.database import connect


def raise_alert(db_path, kind: str, detail: str, at: datetime | None = None) -> bool:
    """Writes one alert. Returns False (writes nothing) if the same alert is still unseen,
    so a loop that retries every 30 seconds cannot fill the table. A database problem also
    returns False: an alert must never stop the work (the audit log still has the event)."""
    detail = detail[:300]
    when = (at or datetime.now(timezone.utc)).isoformat()
    try:
        with connect(db_path) as db:
            same = db.execute("SELECT 1 FROM alerts WHERE kind = ? AND detail = ? AND seen_by IS NULL",
                              (kind, detail)).fetchone()
            if same:
                return False
            db.execute("INSERT INTO alerts (at, kind, detail) VALUES (?,?,?)", (when, kind, detail))
    except sqlite3.Error:
        return False
    return True


def alert_if_needs_human(db_path, case: str, result: str, what: str) -> bool:
    """For the Front Desk workers: they return text, and text starting "needs human" becomes an alert."""
    if not result.startswith("needs human"):
        return False
    return raise_alert(db_path, "needs_human", f"{case}: {what}: {result}")