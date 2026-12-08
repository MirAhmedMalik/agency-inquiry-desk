"""Client rights (spec 16.3): a client may ask to see or delete their data.
A staff member does it from the dashboard; deleting needs a second Owner (four-eyes)
and a recent password. The case number and the audit chain stay, so the chain does not
break. The audit log holds no personal details, so there is nothing to remove there.
"""

import json
import sqlite3

from cryptography.fernet import Fernet

from shared.auth import Denied
from shared.auth.approvals import Approvals, Target, content_hash
from shared.database import connect

# (table, column to blank). Tables from later steps may not exist yet in a database.
BLANK = [("discovery", "data", "''"), ("case_facts", "value", "'[deleted]'"),
         ("srs_versions", "data", "'[deleted]'"), ("change_requests", "text", "'[deleted]'"),
         ("scope_decisions", "request", "'[deleted]'"),
         ("scope_decisions", "suggestion", "'[deleted]'")]
REMOVE = ["held_text"]


def request_text(case_id: str) -> str:
    return json.dumps({"erase_personal_data_of": case_id})


def view(approvals: Approvals, box: Fernet, session: str, case_id: str) -> dict:
    """What we hold about the client, for the client's "show me" request. Logged."""
    who = approvals.auth.require(session, "see_private_details", case_id)
    with connect(approvals.db_path) as db:
        row = db.execute("SELECT p.address, c.status, c.opened FROM cases c JOIN contacts p"
                         " ON p.id = c.contact_id WHERE c.case_id = ?", (case_id,)).fetchone()
        if row is None:
            raise Denied("no such case")
        held = [r[0] for r in db.execute("SELECT content FROM held_text WHERE case_id = ?", (case_id,))]
        facts = [(r[0], r[1]) for r in db.execute("SELECT item, value FROM case_facts WHERE case_id = ?", (case_id,))]
    approvals.audit.append(f"staff:{who.name}", "client_data.view", "shown", case_id=case_id)

    def read(value: str) -> str:
        try:
            return box.decrypt(value.encode()).decode()
        except Exception:  # already erased, or not encrypted
            return value
    return {"case_id": case_id, "address": read(row[0]), "status": row[1], "opened": row[2],
            "emails": [read(h) for h in held], "facts": [(i, read(v)) for i, v in facts]}


def propose_erase(approvals: Approvals, session: str, case_id: str) -> tuple[int, Target]:
    who = approvals.auth.require(session, "delete_client_data", case_id)
    import sqlite3
    from shared.auth import Denied
    db = sqlite3.connect(approvals.db_path)
    try:
        last = db.execute("SELECT MAX(version) FROM approvals WHERE case_id = ? AND item = 'erase'",
                          (case_id,)).fetchone()[0] or 0
        open_one = db.execute("SELECT 1 FROM approvals WHERE case_id = ? AND item = 'erase'"
                              " AND status = 'waiting'", (case_id,)).fetchone()
    finally:
        db.close()
    if open_one:
        raise Denied("a deletion request is already waiting")
    target = Target("approve_data_deletion", case_id, "erase", last + 1, content_hash(request_text(case_id)))
    return approvals.request(target, {f"staff:{who.name}"}), target


def erase(approvals: Approvals, token: str, target: Target, case_id: str) -> dict:
    """Delete the personal details of one case. Counts are returned and logged."""
    if target.action != "approve_data_deletion" or target.case_id != case_id \
            or target.content_hash != content_hash(request_text(case_id)):
        raise Denied("this is not the approved deletion")
    approvals.consume(token, target, "system")
    done = erase_rows(approvals.db_path, case_id)
    from pathlib import Path
    from shared.management.retention import erase_case_files  # inside: retention imports this module
    done["files"] = erase_case_files(Path(approvals.db_path).parent / "mail", case_id)
    approvals.audit.append("system", "client_data.erase", "deleted", case_id=case_id, details=done)
    return done


def erase_rows(db_path, case_id: str) -> dict:
    """The deletion itself, with no approval: used by erase() and by the retention cleanup."""
    done = {}
    with connect(db_path) as db:
        if db.execute("SELECT 1 FROM cases WHERE case_id = ?", (case_id,)).fetchone() is None:
            raise Denied("no such case")
        for table in REMOVE:
            done[table] = db.execute(f"DELETE FROM {table} WHERE case_id = ?", (case_id,)).rowcount
        for table, column, blank in BLANK:
            try:
                done[table] = db.execute(f"UPDATE {table} SET {column} = {blank} WHERE case_id = ?",
                                         (case_id,)).rowcount
            except sqlite3.OperationalError:
                pass  # that step's table is not in this database
        drafts = db.execute("UPDATE drafts SET content = '[deleted]' WHERE approval_id IN"
                            " (SELECT id FROM approvals WHERE case_id = ?)", (case_id,)).rowcount
        # the address goes; the fingerprint that links later emails to this person goes too
        row = db.execute("SELECT contact_id FROM cases WHERE case_id = ?", (case_id,)).fetchone()
        db.execute("UPDATE contacts SET address = '[deleted]', sender_key = ? WHERE id = ?",
                   (f"erased:{case_id}", row[0]))
        db.execute("UPDATE emails SET sender_key = 'erased', text_key = 'erased' WHERE case_id = ?", (case_id,))
        db.execute("UPDATE cases SET status = 'erased' WHERE case_id = ?", (case_id,))
        db.execute("INSERT OR REPLACE INTO stops VALUES (?, 'client data deleted')", (case_id,))
    done["drafts"] = drafts
    return done

