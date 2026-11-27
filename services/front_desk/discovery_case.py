"""The case file and the rules of the discovery conversation. Plain code.

Facts are only ever added, never overwritten. Values are stored encrypted.
"""

import json
from pathlib import Path

from cryptography.fernet import Fernet

from shared.audit import AuditLog
from shared.clock import Clock
from shared.config import _load
from shared.database import connect


class CaseFile:
    def __init__(self, db_path: Path, key_path: Path, audit: AuditLog,
                 clock: Clock | None = None):
        self.db_path, self.audit = db_path, audit
        self.clock = clock or Clock()
        self.box = Fernet(key_path.read_bytes())
        self.rules = _load("discovery.toml")

    def _seal(self, value) -> str:
        return self.box.encrypt(json.dumps(value, ensure_ascii=False).encode()).decode()

    def _open(self, text: str):
        return json.loads(self.box.decrypt(text.encode()))

    def state(self, case_id: str) -> dict:
        """status: asking, summary, confirmed, needs_human."""
        with connect(self.db_path) as db:
            row = db.execute("SELECT rounds, extra, status, last_held, data FROM discovery"
                             " WHERE case_id = ?", (case_id,)).fetchone()
        if row is None:
            return {"rounds": 0, "extra": 0, "status": "asking", "last_held": 0,
                    "asked": [], "asked_ever": [], "summary": ""}
        return {"rounds": row[0], "extra": row[1], "status": row[2], "last_held": row[3],
                **self._open(row[4])}

    def facts(self, case_id: str) -> dict[str, dict]:
        """The current value of all 10 items."""
        current = {item: {"status": "unknown", "value": ""} for item in self.rules["items"]}
        with connect(self.db_path) as db:
            rows = db.execute("SELECT item, status, value FROM case_facts WHERE case_id = ?"
                              " ORDER BY id", (case_id,)).fetchall()
        for item, status, value in rows:
            # a "conflict" row is kept as history but never replaces the old answer
            if status != "conflict":
                current[item] = {"status": status, "value": self._open(value)}
        return current

    def save(self, case_id: str, state: dict, new_facts: list[tuple[str, str, str]] = ()) -> None:
        """Facts and state are saved together, or not at all."""
        with connect(self.db_path) as db:
            for item, status, value in new_facts:
                db.execute("INSERT INTO case_facts (case_id, round, at, item, status, value)"
                           " VALUES (?,?,?,?,?,?)",
                           (case_id, state["rounds"], self.clock.now().isoformat(), item,
                            status, self._seal(value)))
            db.execute("INSERT OR REPLACE INTO discovery VALUES (?,?,?,?,?,?)",
                       (case_id, state["rounds"], state["extra"], state["status"],
                        state["last_held"],
                        self._seal({k: state[k] for k in ("asked", "asked_ever", "summary")})))
        self.audit.append("discovery_rules", "casefile.save", state["status"], case_id=case_id,
                          details={"round": state["rounds"],
                                   "facts": [f"{i}:{s}" for i, s, _ in new_facts]})

    def round_limit(self, state: dict) -> int:
        return self.rules["max_rounds"] + state["extra"]

    def reopen_after_demo(self, case_id: str) -> None:
        """The demo changed what the client wants: one extra round, once."""
        state = self.state(case_id)
        state["extra"] = self.rules["demo_extra_rounds"]
        state["status"] = "asking"
        self.save(case_id, state)

    def confirm(self, case_id: str) -> None:
        """Only after the client agreed with the summary."""
        state = self.state(case_id)
        if state["status"] != "summary":
            raise ValueError("there is no summary waiting to be confirmed")
        state["status"] = "confirmed"
        self.save(case_id, state)

    # ---- emails, written by code around the checked questions ----

    def questions_email(self, case_id: str, questions: list[dict]) -> str:
        text = self.rules["email"]
        lines = [f"Subject: A few easy questions [{case_id}]", text["greeting"], "",
                 text["thanks"], text["questions_intro"], ""]
        for number, question in enumerate(questions, 1):
            choices = ", ".join([*question["choices"], "Not sure"])
            lines += [f"{number}. {question['text']}", f"   Choose: {choices}",
                      f"   Example: {question['example']}", ""]
        return self._finish(lines, text["questions_next"])

    def summary_email(self, case_id: str) -> str:
        text, labels = self.rules["email"], self.rules["labels"]
        lines = [f"Subject: What we understood [{case_id}]", text["greeting"], "",
                 text["thanks"], text["summary_intro"], ""]
        for item, fact in self.facts(case_id).items():
            value = fact["value"] or text["unknown_note"]
            note = " " + text["assumed_note"] if fact["status"] == "assumed" else ""
            lines.append(f"- {labels[item]}: {value}{note}")
        return self._finish([*lines, ""], text["summary_next"])

    def _finish(self, lines: list[str], next_step: str) -> str:
        text = self.rules["email"]
        return "\n".join([*lines, next_step, text["human_line"], "", text["ai_line"],
                          text["sign"], ""])
