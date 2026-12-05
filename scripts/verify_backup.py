"""Check a backup folder: file hashes against manifest.json, then the audit chain on the copy.
Usage: python scripts/verify_backup.py [backups/<folder>]   (no argument = newest backup)
Changes nothing. No key, no AI call.
"""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shared.audit import AuditLog  # noqa: E402


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    folders = sorted((ROOT / "backups").glob("*")) if not args else [Path(args[0])]
    if not folders:
        sys.exit("No backup found. Run scripts/backup.py --yes first.")
    folder = folders[-1]
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    bad = [n for n, d in manifest.items() if hashlib.sha256((folder / n).read_bytes()).hexdigest() != d]
    problems = AuditLog(folder / "audit.db", folder / "audit.key").verify()
    print(f"{folder.name}: {len(manifest)} files, hash mismatches {bad or 'none'}, "
          f"audit chain {'intact' if not problems else 'PROBLEM: ' + '; '.join(problems)}")
    sys.exit(1 if bad or problems else 0)


if __name__ == "__main__":
    main()