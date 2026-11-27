"""Emergency stop and paused cases. Read fresh from the database on every check,
so a stop takes effect at the very next action in every service.
"""

from pathlib import Path

from shared.database import connect


class Stopped(Exception):
    """The system or this case is stopped. Nothing may run."""


def is_stopped(db, case_id: str | None = None) -> bool:
    rows = db.execute("SELECT scope FROM stops WHERE scope IN ('system', ?)", (case_id or "",))
    return rows.fetchone() is not None


class Control:
    def __init__(self, db_path: Path):
        self.db_path = db_path

    def stopped(self, case_id: str | None = None) -> bool:
        with connect(self.db_path) as db:
            return is_stopped(db, case_id)

    def check(self, case_id: str | None = None) -> None:
        if self.stopped(case_id):
            raise Stopped("stopped")

    def stop_case(self, case_id: str, reason: str) -> None:
        """Stopping is always safe, so a signed management message may call this."""
        with connect(self.db_path) as db:
            db.execute("INSERT OR REPLACE INTO stops VALUES (?, ?)", (case_id, reason))
