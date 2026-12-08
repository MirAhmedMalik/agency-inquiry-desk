"""Dev staff for the real-Gmail run. Fake password, fake data, no LLM.
  dev_staff.py create        make the users (once)
  dev_staff.py code approver print the 6-digit phone code (valid about 30 s)"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shared.audit import AuditLog  # noqa: E402
from shared.auth import rules  # noqa: E402
from shared.auth.secrets_tools import totp_code  # noqa: E402
from shared.auth.staff import StaffAuth  # noqa: E402
from shared.database import connect, data_dir  # noqa: E402
from shared.settings import load_settings  # noqa: E402

PASSWORD = "fake-dev-password-1"  # pragma: allowlist secret
folder = data_dir(load_settings().app_env)
logins = folder / "dev_logins.json"
command = sys.argv[1] if len(sys.argv) > 1 else ""
if command == "code":
    print(totp_code(json.loads(logins.read_text(encoding="utf-8"))[sys.argv[2]], int(time.time()) // 30))
elif command == "create":
    audit = AuditLog(folder / "audit.db", folder / "audit.key")
    auth = StaffAuth(folder / "main.db", folder / "field.key", audit)
    secrets = json.loads(logins.read_text(encoding="utf-8")) if logins.exists() else {}
    for name in ("owner_a", "owner_b"):
        try:
            secrets[name] = auth.bootstrap_owner(name, PASSWORD)
        except Exception as error:
            print(name, "skipped:", type(error).__name__, error)
    with connect(auth.db_path) as db:
        for role in rules()["roles"][1:]:
            try:
                secrets[role] = auth._insert(db, role, PASSWORD, [role])
            except Exception as error:
                print(role, "skipped:", type(error).__name__, error)
    logins.write_text(json.dumps(secrets, indent=2), encoding="utf-8")
    print("Users:", ", ".join(secrets))