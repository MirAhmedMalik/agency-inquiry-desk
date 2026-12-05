"""One place to tell staff that something needs a human (shows on the dashboard Alerts table)."""

from datetime import datetime, timezone

from shared.database import connect


def raise_alert(db_path, kind: str, detail: str, at: datetime | None = None) -> bool:
    """Writes one alert. Returns False (writes nothing) if the same alert is still unseen,
    so a loop that retries every 30 seconds cannot fill the table."""
    detail = detail[:300]
    when = (at or datetime.now(timezone.utc)).isoformat()
    with connect(db_path) as db:
        same = db.execute("SELECT 1 FROM alerts WHERE kind = ? AND detail = ? AND seen_by IS NULL",
                          (kind, detail)).fetchone()
        if same:
            return False
        db.execute("INSERT INTO alerts (at, kind, detail) VALUES (?,?,?)", (when, kind, detail))
    return True