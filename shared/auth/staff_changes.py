"""Adding staff and changing roles: one Owner prepares, another approves."""

import json

from shared.auth import Denied
from shared.auth.approvals import Approvals, Target, content_hash
from shared.database import connect


def change_text(username: str, roles: list[str]) -> str:
    return json.dumps({"user": username, "roles": sorted(roles)})


def propose(approvals: Approvals, session: str, username: str, roles: list[str],
            version: int) -> tuple[int, Target]:
    who = approvals.auth.require(session, "manage_staff")
    approvals.auth._check_roles(roles)
    target = Target("approve_staff_change", None, f"staff:{username}", version,
                    content_hash(change_text(username, roles)))
    # the person being changed cannot approve their own change either
    return approvals.request(target, {f"staff:{who.name}", f"staff:{username}"}), target


def apply(approvals: Approvals, token: str, target: Target, username: str, roles: list[str],
          new_password: str | None = None) -> str | None:
    """Make the approved change. An empty role list removes access. For a new
    account, returns the phone-app secret."""
    auth = approvals.auth
    if target.item != f"staff:{username}" \
            or content_hash(change_text(username, roles)) != target.content_hash:
        raise Denied("this is not the approved change")
    approvals.consume(token, target, "system")
    secret = None
    with connect(auth.db_path) as db:
        row = db.execute("SELECT roles FROM staff WHERE username = ?", (username,)).fetchone()
        if row is None:
            secret = auth._insert(db, username, new_password or "", roles)
        else:
            if "owner" in json.loads(row[0]) and "owner" not in roles \
                    and auth._owner_count(db) <= 1:
                raise Denied("the last Owner cannot be removed")
            db.execute("UPDATE staff SET roles = ? WHERE username = ?",
                       (json.dumps(sorted(roles)), username))
            db.execute("DELETE FROM sessions WHERE username = ?", (username,))
    auth.audit.append("system", "staff.change", "ok",
                      details={"user": username, "roles": sorted(roles)})
    return secret
