"""Check the fake data and build the solution sheets. Safe to run again.

  seed.py          check and build
  seed.py --lock   a person has read the sheet words and locks them
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shared import sheets  # noqa: E402
from shared.catalog import Catalog  # noqa: E402
from shared.database import data_dir  # noqa: E402
from shared.settings import load_settings  # noqa: E402

catalog = Catalog()
if "--lock" in sys.argv:
    sheets.lock_all(catalog)
    print("Sheet words locked.")
folder = data_dir(load_settings().app_env) / "sheets"
for solution_id in sorted(catalog.solutions):
    sheets.build(catalog, solution_id, folder)
print(f"Catalog: {len(catalog.solutions)} solutions, {len(catalog.past_projects)} past "
      f"projects. Sheets built in {folder}")
