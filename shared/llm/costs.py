"""Cost caps, checked in code before every call."""

from datetime import datetime
from pathlib import Path

from shared.clock import Clock, to_pakistan
from shared.database import connect
from shared.llm.types import CapReached


def price(input_tokens: int, output_tokens: int, provider) -> float:
    return (input_tokens * provider.usd_per_million_input
            + output_tokens * provider.usd_per_million_output) / 1_000_000


def estimate_tokens(text: str) -> int:
    # Deliberately high: counting bytes can only overestimate tokens.
    return len(text.encode("utf-8")) + 50


class CostLedger:
    def __init__(self, db_path: Path, caps: dict, clock: Clock):
        self.db_path, self.caps, self.clock = db_path, caps, clock

    def _spent(self, db) -> list[tuple[str, str | None, float]]:
        return db.execute("SELECT at, case_id, usd FROM llm_costs").fetchall()

    def reserve(self, request, provider, usd: float) -> tuple[int, list[str]]:
        """Book the estimate, or raise CapReached. Returns (row id, warnings)."""
        now = self.clock.now()
        today = to_pakistan(now).date()
        with connect(self.db_path) as db:
            rows = self._spent(db)
            used = {
                "total": sum(r[2] for r in rows),
                "daily": sum(r[2] for r in rows
                             if to_pakistan(datetime.fromisoformat(r[0])).date() == today),
            }
            if request.case_id is not None:
                used["per_case"] = sum(r[2] for r in rows if r[1] == request.case_id)
            warnings = []
            for name, spent in used.items():
                after = spent + usd
                # a free call is never blocked
                if usd > 0 and after > self.caps[name] + 1e-12:
                    raise CapReached(f"{name} cap of {self.caps[name]} USD would be passed")
                if usd > 0 and after >= self.caps["warn_at"] * self.caps[name]:
                    warnings.append(name)
            row_id = db.execute(
                "INSERT INTO llm_costs (at, case_id, agent, provider, model, usd) VALUES (?,?,?,?,?,?)",
                (now.isoformat(), request.case_id, request.agent, provider.name, provider.model, usd),
            ).lastrowid
        return row_id, warnings

    def settle(self, row_id: int, usd: float) -> None:
        """Replace the estimate with the real cost."""
        with connect(self.db_path) as db:
            db.execute("UPDATE llm_costs SET usd = ? WHERE id = ?", (usd, row_id))

    def total(self) -> float:
        with connect(self.db_path) as db:
            return sum(r[2] for r in self._spent(db))
