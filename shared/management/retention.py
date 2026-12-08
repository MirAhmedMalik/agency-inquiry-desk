"""Retention cleanup (spec 16.2), plain code, no LLM.
Raw emails in mail/processed: 30 days. Case data: 90 days after the case is Closed, Declined or
Cancelled, and 90 days after the last mail for a case that went cold. A project that is ready or
handed off is never cold. The audit log is only pruned (AuditLog.prune keeps the chain valid). Outbox mails and proposal PDFs of an erased case go with it. Runs once a week."""

import re
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from shared.database import connect
from shared.management.client_rights import erase_rows

MAIL_DAYS = 30
CASE_DAYS = 90
EVERY_DAYS = 7
AUDIT_DAYS = 365  # audit records older than this are pruned (spec 16.2)
FINISHED = ("Closed", "Declined", "Cancelled")
RUNNING = ("ready", "handed_off")


def _time(text):
    try:
        moment = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None  # a date that cannot be read never causes a deletion
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _has(db, table: str) -> bool:
    return db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                      (table,)).fetchone() is not None


def due_cases(db_path, now: datetime) -> list[tuple[str, str]]:
    """Cases whose data has outlived its period: [(case_id, reason)]."""
    limit = now - timedelta(days=CASE_DAYS)
    due: dict[str, str] = {}
    with connect(db_path) as db:
        known = {row[0]: row[1] for row in db.execute("SELECT case_id, status FROM cases")}
        latest = {}
        if _has(db, "case_marks"):
            for case_id, state, at in db.execute("SELECT case_id, state, at FROM case_marks ORDER BY id"):
                latest[case_id] = (state, at)
        for case_id, (state, at) in latest.items():
            moment = _time(at)
            if state in FINISHED and known.get(case_id, "erased") != "erased" \
                    and moment is not None and moment <= limit:
                due[case_id] = f"{state.lower()} more than {CASE_DAYS} days ago"
        flow = {}
        if _has(db, "srs_flow"):
            flow = {row[0]: row[1] for row in db.execute("SELECT case_id, state FROM srs_flow")}
        for case_id, status in known.items():
            if status == "erased" or case_id in due or latest.get(case_id, ("",))[0] in FINISHED \
                    or flow.get(case_id) in RUNNING:
                continue
            times = [row[0] for row in db.execute("SELECT opened FROM cases WHERE case_id = ?", (case_id,))]
            for table in ("emails", "sent_mail"):
                if _has(db, table):
                    times += [row[0] for row in db.execute(
                        f"SELECT at FROM {table} WHERE case_id = ?", (case_id,))]
            moments = [_time(value) for value in times]
            if moments and None not in moments and max(moments) <= limit:
                due[case_id] = f"no mail for {CASE_DAYS} days"
    return sorted(due.items())


def old_mail(mail_folder, now: datetime) -> list[Path]:
    folder = Path(mail_folder) / "processed"
    if not folder.is_dir():
        return []
    limit = (now - timedelta(days=MAIL_DAYS)).timestamp()
    return [f for f in folder.iterdir() if f.is_file() and f.stat().st_mtime <= limit]


SAFE_ID = re.compile(r"^[A-Za-z0-9_-]+$")


def erase_case_files(mail_folder, case_id: str) -> int:
    """Delete the outbox mails (mail/outbox/<case>-*.eml) and the proposal folder
    (proposals/<case>, next to mail/) of one case. Returns how many files went.
    A case id with anything but letters, digits, - and _ is ignored (no path tricks)."""
    if not SAFE_ID.match(str(case_id)):
        return 0
    mail = Path(mail_folder)
    count = 0
    if (mail / "outbox").is_dir():
        for path in (mail / "outbox").glob(f"{case_id}-*.eml"):
            try:
                path.unlink()
                count += 1
            except OSError:
                pass
    work = mail.parent / "proposals" / case_id
    if work.is_dir():
        count += sum(1 for path in work.rglob("*") if path.is_file())
        shutil.rmtree(work, ignore_errors=True)
    return count


def run(db_path, mail_folder, audit, now: datetime | None = None, apply: bool = True) -> dict:
    now = now or datetime.now(timezone.utc)
    cases, mails = due_cases(db_path, now), old_mail(mail_folder, now)
    if not apply:
        return {"cases": cases, "mail_files": len(mails)}
    files = 0
    for case_id, why in cases:
        done = erase_rows(db_path, case_id)
        audit.append("system", "retention.erase", "deleted", case_id=case_id,
                     details={"why": why, **done})
        files += erase_case_files(mail_folder, case_id)
    if files:
        audit.append("system", "retention.files", "deleted", details={"files": files})
    deleted = 0
    for path in mails:
        try:
            path.unlink()
            deleted += 1
        except OSError:
            pass
    if mails:
        audit.append("system", "retention.mail", "deleted", details={"files": deleted})
    if hasattr(audit, "prune"):
        try:
            audit.prune(now - timedelta(days=AUDIT_DAYS))
        except ValueError as problem:  # a broken chain is never pruned; say so and go on
            audit.append("system", "retention.audit", "refused", details={"why": str(problem)[:200]})
    return {"cases": cases, "mail_files": deleted}


def run_if_due(db_path, mail_folder, audit, now: datetime | None = None) -> dict | None:
    """Run the cleanup at most once every EVERY_DAYS days (the time is kept in controls)."""
    now = now or datetime.now(timezone.utc)
    with connect(db_path) as db:
        row = db.execute("SELECT value FROM controls WHERE key = 'retention_last_run'").fetchone()
    last = _time(row[0]) if row else None
    if last is not None and now - last < timedelta(days=EVERY_DAYS):
        return None
    result = run(db_path, mail_folder, audit, now)
    with connect(db_path) as db:
        db.execute("DELETE FROM controls WHERE key = 'retention_last_run'")
        db.execute("INSERT INTO controls (key, value) VALUES ('retention_last_run', ?)",
                   (now.isoformat(),))
    return result