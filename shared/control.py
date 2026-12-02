"""Emergency stop, paused cases and agents, and the running mode. Read fresh from the
database on every check, so a stop takes effect at the very next action in every service.
"""

from pathlib import Path

from shared.database import connect


class Stopped(Exception):
    """The system or this case is stopped. Nothing may run."""


def is_stopped(db, case_id: str | None = None) -> bool:
    rows = db.execute("SELECT scope FROM stops WHERE scope IN ('system', ?)", (case_id or "",))
    return rows.fetchone() is not None


MODES = ("normal", "safe", "maintenance")


def current_mode(db) -> str:
    row = db.execute("SELECT value FROM controls WHERE key = 'mode'").fetchone()
    return row[0] if row else "normal"


def team_of(agent: str) -> str | None:
    from shared.config import _load  # late: keeps this module light
    for team, agents in _load("management.toml")["teams"].items():
        if agent in agents:
            return team
    return None


def agent_paused(db, agent: str) -> bool:
    scopes = [f"agent:{agent}"] + ([f"team:{team_of(agent)}"] if team_of(agent) else [])
    marks = ",".join("?" * len(scopes))
    return db.execute(f"SELECT 1 FROM pauses WHERE scope IN ({marks})", scopes).fetchone() is not None


class Control:
    def __init__(self, db_path: Path):
        self.db_path = db_path

    def stopped(self, case_id: str | None = None) -> bool:
        with connect(self.db_path) as db:
            return is_stopped(db, case_id)

    def check(self, case_id: str | None = None, agent: str | None = None) -> None:
        with connect(self.db_path) as db:
            if is_stopped(db, case_id):
                raise Stopped("stopped")
            if agent and agent_paused(db, agent):
                raise Stopped(f"{agent} is paused")

    def mode(self) -> str:
        with connect(self.db_path) as db:
            return current_mode(db)

    def sends_alone(self) -> bool:
        """Fixed-template messages may go without a person only in normal mode."""
        return self.mode() == "normal"

    def stop_case(self, case_id: str, reason: str) -> None:
        """Stopping is always safe, so a signed management message may call this."""
        with connect(self.db_path) as db:
            db.execute("INSERT OR REPLACE INTO stops VALUES (?, ?)", (case_id, reason))
