"""Check that the audit log chain is intact. Exit code 1 means it is not."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shared.audit import AuditLog  # noqa: E402
from shared.database import data_dir  # noqa: E402
from shared.settings import load_settings  # noqa: E402

folder = data_dir(load_settings().app_env)
if not (folder / "audit.db").exists():
    sys.exit("No audit log yet. Run the setup script first.")
problems = AuditLog(folder / "audit.db", folder / "audit.key").verify()
print("Audit log: intact." if not problems else "Audit log: PROBLEM: " + "; ".join(problems))
sys.exit(1 if problems else 0)
