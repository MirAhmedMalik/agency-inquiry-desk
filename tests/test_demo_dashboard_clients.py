"""The Client data view works on the demo data: both demo cases show their own address and email."""

import json
import time
from cryptography.fernet import Fernet

from scripts import demo_dashboard
from shared.audit import AuditLog
from shared.auth.approvals import Approvals
from shared.auth.secrets_tools import totp_code
from shared.auth.staff import StaffAuth
from shared.management import client_rights


def test_client_data_view_works_on_the_demo_cases(tmp_path):
    folder = tmp_path / "demo"
    demo_dashboard.build(folder)
    secrets = json.loads((folder / demo_dashboard.LOGINS).read_text(encoding="utf-8"))
    audit = AuditLog(folder / "audit.db", folder / "audit.key")
    auth = StaffAuth(folder / "main.db", folder / "field.key", audit)
    box = Fernet((folder / "field.key").read_bytes())
    token = auth.login("cse", demo_dashboard.PASSWORD, totp_code(secrets["cse"], int(time.time()) // 30))
    approvals = Approvals(auth)
    first = client_rights.view(approvals, box, token, "C-1")
    second = client_rights.view(approvals, box, token, "C-2")
    assert first["address"] == "client1@example.com" and second["address"] == "client2@example.com"
    assert first["emails"] and second["emails"] and first["facts"] and second["facts"]