"""Back up this environment's databases and keys into backups/<env>-<time>/.
Without --yes it only lists what it would copy. No key, no AI call.
Databases are copied with the SQLite backup call (safe while a service runs).
Every copy is read back and checked by SHA-256 against manifest.json.
The copies are NOT encrypted: keep them on the USB drive and use BitLocker.
"""

import hashlib
import json
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shared.database import data_dir  # noqa: E402
from shared.settings import load_settings  # noqa: E402


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    env = load_settings().app_env
    source = data_dir(env)
    files = [p for p in sorted(source.rglob("*")) if p.is_file() and p.suffix in (".db", ".key", ".checkpoint")]
    target = ROOT / "backups" / f"{env}-{datetime.now():%Y%m%d-%H%M%S}"
    print(f"Environment {env}: {len(files)} files from {source}")
    for p in files:
        print("  ", p.relative_to(source))
    if "--yes" not in sys.argv:
        print(f"Nothing copied. Add --yes to copy into {target}")
        return
    manifest = {}
    for p in files:
        out = target / p.relative_to(source)
        out.parent.mkdir(parents=True, exist_ok=True)
        if p.suffix == ".db":
            src, dst = sqlite3.connect(p), sqlite3.connect(out)
            src.backup(dst)
            src.close()
            dst.close()
        else:
            shutil.copy2(p, out)
        manifest[str(p.relative_to(source))] = sha(out)
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    bad = [name for name, digest in manifest.items() if sha(target / name) != digest]
    print(f"Copied {len(manifest)} files to {target}. Read-back check: {'FAILED ' + str(bad) if bad else 'ok'}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()