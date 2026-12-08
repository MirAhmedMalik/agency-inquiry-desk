"""Starts the control panel on this computer only: http://127.0.0.1:8703/"""

from types import SimpleNamespace

import uvicorn
from cryptography.fernet import Fernet

from services.back_office.srs.flow import SrsFlow
from services.front_desk.agents.scope_watcher import ScopeDesk
from services.dashboard.app import build_app
from shared.approval_queue import ApprovalQueue
from shared.audit import AuditLog
from shared.auth.approvals import Approvals
from shared.auth.staff import StaffAuth
from shared.database import data_dir
from shared.management.overview import Overview
from shared.management.panel import Panel
from shared.settings import load_settings

PORT = 8703

if __name__ == "__main__":
    folder = data_dir(load_settings().app_env)
    from services.back_office.after_deal import AfterDeal
    from shared.catalog import Catalog
    audit = AuditLog(folder / "audit.db", folder / "audit.key")
    auth = StaffAuth(folder / "main.db", folder / "field.key", audit)
    box = Fernet((folder / "field.key").read_bytes())
    approvals = Approvals(auth)
    queue = ApprovalQueue(approvals, box)
    ctx = SimpleNamespace(auth=auth, panel=Panel(auth), overview=Overview(folder / "main.db", audit),
                          queue=queue, audit=audit, srs=SrsFlow(folder / "main.db", auth, queue),
                          scope=ScopeDesk(folder / "main.db", auth),
                          after_deal=AfterDeal(folder / "main.db", auth, Catalog()),
                          clients=SimpleNamespace(approvals=approvals, box=box, db_path=folder / "main.db"))
    uvicorn.run(build_app(ctx), host="127.0.0.1", port=PORT, log_level="warning")
