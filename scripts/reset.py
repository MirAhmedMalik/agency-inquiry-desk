"""Delete this environment's local data (cases, audit log, keys) and start fresh.

Asks you to type the environment name. Only dev and test can be reset.
"""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shared.database import data_dir  # noqa: E402
from shared.settings import load_settings  # noqa: E402

environment = load_settings().app_env
if environment not in ("dev", "test"):
    sys.exit("Only the dev and test environments can be reset.")
folder = data_dir(environment)
print(f"This deletes everything in {folder}")
if input(f"Type {environment} to confirm: ").strip() != environment:
    sys.exit("Nothing was deleted.")
if folder.exists():
    shutil.rmtree(folder)
for script in ("init_db.py", "seed.py"):
    subprocess.run([sys.executable, ROOT / "scripts" / script], check=True)
