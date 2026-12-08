"""The audit log: kept apart, append-only, and chained.

Every record carries a keyed fingerprint (HMAC) of itself plus the record
before it. Changing, removing, or reordering a record breaks the chain. A
signed checkpoint file remembers the last record, so cutting records off the
end is noticed too.

Agents get only an AuditLog.append function. Reading is for checks and staff.
"""

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from shared.clock import Clock
from shared.database import connect

SCHEMA = """
CREATE TABLE IF NOT EXISTS audit (
    seq INTEGER PRIMARY KEY,
    at TEXT NOT NULL,
    case_id TEXT,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    result TEXT NOT NULL,
    details TEXT NOT NULL,
    versions TEXT NOT NULL,
    hash TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit
    BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
"""
DELETE_TRIGGER = """CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit
    BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;"""
# Remembers the last pruned record (number and hash), signed with the audit key.
ANCHOR_TABLE = """CREATE TABLE IF NOT EXISTS audit_anchor (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    seq INTEGER NOT NULL,
    hash TEXT NOT NULL,
    sig TEXT NOT NULL
);"""
SCHEMA += "\n" + DELETE_TRIGGER + "\n" + ANCHOR_TABLE + "\n"
FIELDS = "seq, at, case_id, actor, action, result, details, versions"
START = "0" * 64

# Backstop only: callers must pass case numbers, never names or message text.
_HIDE = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[email]"),
    # card, phone, and ID numbers (10 or more digits, spaces or dashes allowed)
    (re.compile(r"(?<![\w.:-])\+?\d(?:[ -]?\d){9,18}(?![\w.:-])"), "[number]"),
    (re.compile(r"(?i)\b(password|token|secret|api[_ -]?key)(\s*[:=]\s*)\S+"), r"\1\2[hidden]"),
]
_SECRET_NAMES = ("password", "token", "secret", "api_key", "apikey")


def hide_personal(value):
    if isinstance(value, str):
        for pattern, replacement in _HIDE:
            value = pattern.sub(replacement, value)
        return value
    if isinstance(value, dict):
        return {
            str(hide_personal(str(k))): "[hidden]"
            if str(k).lower() in _SECRET_NAMES else hide_personal(v)
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [hide_personal(v) for v in value]
    return value


def _moment(text):
    try:
        moment = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None  # a time that cannot be read never causes a deletion
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def create_key(path: Path) -> None:
    """The chain key lives outside the database. An existing key is kept."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(secrets.token_bytes(32))


class AuditLog:
    def __init__(self, db_path: Path, key_path: Path, clock: Clock | None = None):
        self.db_path = db_path
        self.checkpoint_path = db_path.with_suffix(".checkpoint")
        self._key = key_path.read_bytes()
        self._clock = clock or Clock()

    @classmethod
    def create(cls, db_path: Path, key_path: Path, clock: Clock | None = None) -> "AuditLog":
        db_path.parent.mkdir(parents=True, exist_ok=True)
        is_new = not db_path.exists()
        create_key(key_path)
        db = sqlite3.connect(db_path)
        try:
            db.executescript(SCHEMA)
        finally:
            db.close()
        log = cls(db_path, key_path, clock)
        if is_new:
            log._write_checkpoint(0, START)
        return log

    def _sign(self, *parts) -> str:
        data = json.dumps(parts, ensure_ascii=False).encode("utf-8")
        return hmac.new(self._key, data, hashlib.sha256).hexdigest()

    def _write_checkpoint(self, seq: int, last_hash: str) -> None:
        content = {"seq": seq, "hash": last_hash, "sig": self._sign("checkpoint", seq, last_hash)}
        temp = self.checkpoint_path.with_suffix(".tmp")
        temp.write_text(json.dumps(content), encoding="utf-8")
        temp.replace(self.checkpoint_path)

    def append(self, actor: str, action: str, result: str, *, case_id: str | None = None,
               details: dict | None = None, versions: dict | None = None) -> int:
        with connect(self.db_path) as db:
            last = db.execute("SELECT seq, hash FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
            seq, previous = (last[0] + 1, last[1]) if last else (1, START)
            row = (
                seq, self._clock.now().isoformat(), case_id,
                hide_personal(actor), hide_personal(action), hide_personal(result),
                json.dumps(hide_personal(details or {}), sort_keys=True, ensure_ascii=False),
                json.dumps(versions or {}, sort_keys=True, ensure_ascii=False),
            )
            new_hash = self._sign(previous, *row)
            db.execute(f"INSERT INTO audit ({FIELDS}, hash) VALUES (?,?,?,?,?,?,?,?,?)",
                       (*row, new_hash))
        # Written after the record is saved. A crash in between leaves the log
        # one record ahead of the checkpoint, which verify() accepts.
        # Under the write lock, so two services never write the file at once.
        with connect(self.db_path) as db:
            self._write_checkpoint(*db.execute(
                "SELECT seq, hash FROM audit ORDER BY seq DESC LIMIT 1").fetchone())
        return seq

    def verify(self) -> list[str]:
        """Return the problems found. An empty list means the chain is intact."""
        with connect(self.db_path) as db:
            return self._problems(db)

    def _problems(self, db) -> list[str]:
        rows = db.execute(f"SELECT {FIELDS}, hash FROM audit ORDER BY seq").fetchall()
        # read under the same lock as the records
        try:
            text = self.checkpoint_path.read_text(encoding="utf-8")
        except OSError:
            text = ""
        db.execute(ANCHOR_TABLE)
        anchor = db.execute("SELECT seq, hash, sig FROM audit_anchor WHERE id = 1").fetchone()
        start, previous = 0, START
        if anchor is not None:  # records before the anchor were pruned on purpose
            start, anchor_hash, signature = anchor
            try:
                intact = hmac.compare_digest(self._sign("anchor", start, anchor_hash), signature)
            except TypeError:
                intact = False
            if not intact:
                return ["anchor was changed"]
            previous = anchor_hash
        hashes = {start: previous}
        for expected, (*row, stored) in enumerate(rows, start=start + 1):
            if row[0] != expected:
                return [f"record {expected} is missing"]
            if not hmac.compare_digest(self._sign(previous, *row), stored):
                return [f"record {expected} was changed (chain broken)"]
            previous = hashes[expected] = stored
        try:
            mark = json.loads(text)
            signed = hmac.compare_digest(self._sign("checkpoint", mark["seq"], mark["hash"]), mark["sig"])
        except (ValueError, KeyError, TypeError):
            return ["checkpoint is missing or unreadable"]
        if not signed:
            return ["checkpoint was changed"]
        if hashes.get(mark["seq"]) != mark["hash"]:
            return ["records were removed or replaced at the end of the log"]
        return []

    def prune(self, before) -> int:
        """Remove the oldest unbroken run of records older than `before` (a time or ISO text).
        The newest record always stays. Refuses if the chain is not intact. The delete block is
        lifted only inside this one transaction and put back before it ends. A signed anchor
        keeps the last removed record's number and hash so verify() can start from it."""
        limit = _moment(before.isoformat() if hasattr(before, "isoformat") else before)
        if limit is None:
            raise ValueError("prune needs a readable time")
        with connect(self.db_path) as db:
            problems = self._problems(db)
            if problems:
                raise ValueError("audit log is not intact, nothing pruned: " + problems[0])
            rows = db.execute("SELECT seq, at, hash FROM audit ORDER BY seq").fetchall()
            cut = None
            for seq, at, stored in rows[:-1]:  # the newest record is never removed
                moment = _moment(at)
                if moment is None or moment >= limit:
                    break
                cut = (seq, stored)
            if cut is None:
                return 0
            db.execute("DROP TRIGGER IF EXISTS audit_no_delete")
            count = db.execute("DELETE FROM audit WHERE seq <= ?", (cut[0],)).rowcount
            db.execute("INSERT OR REPLACE INTO audit_anchor (id, seq, hash, sig) VALUES (1, ?, ?, ?)",
                       (cut[0], cut[1], self._sign("anchor", cut[0], cut[1])))
            db.execute(DELETE_TRIGGER)
        self.append("system", "audit.prune", "pruned", details={"records": count, "up_to": cut[0]})
        return count

    def read(self, case_id: str | None = None, *, viewer: str) -> list[dict]:
        """Records in order. Looking at the log is itself recorded."""
        self.append(viewer, "audit.view", "ok", case_id=case_id)
        query = f"SELECT {FIELDS} FROM audit"
        args = ()
        if case_id is not None:
            query, args = query + " WHERE case_id = ?", (case_id,)
        with connect(self.db_path) as db:
            rows = db.execute(query + " ORDER BY seq", args).fetchall()
        names = FIELDS.split(", ")
        return [dict(zip(names, row)) for row in rows]

    def recent(self, since: str) -> list[dict]:
        """Records since a time, for the Watchdog and reports. Not recorded itself
        (the Watchdog runs often), and it returns no details."""
        with connect(self.db_path) as db:
            rows = db.execute("SELECT seq, at, case_id, actor, action, result FROM audit"
                              " WHERE at >= ? ORDER BY seq", (since,)).fetchall()
        return [dict(zip(("seq", "at", "case_id", "actor", "action", "result"), r)) for r in rows]
