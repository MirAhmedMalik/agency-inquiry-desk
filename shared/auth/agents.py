"""Each agent has its own key, least access, and works on one case at a time.

Only plain code (the Coordinator) issues keys.
"""

import secrets

from shared.audit import AuditLog
from shared.auth import Denied, rules
from shared.auth.approvals import Approvals, Target
from shared.auth.secrets_tools import fingerprint
from shared.control import is_stopped
from shared.database import connect


class AgentAuth:
    def __init__(self, approvals: Approvals, audit: AuditLog, config: dict | None = None):
        self.approvals, self.audit = approvals, audit
        self.db_path = approvals.db_path
        self.rules = config or rules()

    def issue(self, agent: str, case_id: str) -> str:
        """A key for one agent on one case. Replaces any earlier one."""
        if agent not in self.rules["agents"]:
            raise Denied("unknown agent")
        key = secrets.token_urlsafe(32)
        with connect(self.db_path) as db:
            if is_stopped(db, case_id):
                raise Denied("stopped")
            db.execute("INSERT OR REPLACE INTO agent_keys VALUES (?,?,?)",
                       (agent, case_id, fingerprint(key)))
        return key

    def require(self, agent: str, key: str, case_id: str, action: str,
                token: str | None = None, target: Target | None = None) -> None:
        """The one permission check for agents. Every decision is logged."""
        reason = None
        with connect(self.db_path) as db:
            row = db.execute("SELECT fingerprint FROM agent_keys WHERE agent = ? AND case_id = ?",
                             (agent, case_id)).fetchone()
            if is_stopped(db, case_id):
                reason = "stopped"
            elif row is None or not secrets.compare_digest(row[0], fingerprint(key)):
                reason = "no valid key for this case"
            elif action not in self.rules["agents"].get(agent, []):
                reason = "agent not allowed"
        if reason is None and action in self.rules["agent_rules"]["needs_token"]:
            if token is None or target is None or target.case_id != case_id \
                    or target.action != "approve_handoff":
                reason = "an approval token for this case is required"
            else:
                try:
                    self.approvals.consume(token, target, agent)
                except Denied as problem:
                    reason = str(problem)
        self.audit.append(agent, "permission", "deny" if reason else "allow", case_id=case_id,
                          details={"for": action, **({"reason": reason} if reason else {})})
        if reason:
            raise Denied(reason)
