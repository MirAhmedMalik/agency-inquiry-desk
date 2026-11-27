"""Create the databases for the current environment. Safe to run again."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shared.a2a.signing import create_keys  # noqa: E402
from shared.audit import AuditLog  # noqa: E402
from shared.auth.staff import create_encryption_key  # noqa: E402
from shared.database import create_database, data_dir  # noqa: E402
from shared.settings import load_settings  # noqa: E402

folder = data_dir(load_settings().app_env)
create_database(folder / "main.db")
AuditLog.create(folder / "audit.db", folder / "audit.key")
create_keys(folder / "keys")
create_encryption_key(folder / "field.key")
print(f"Databases ready in {folder}")
