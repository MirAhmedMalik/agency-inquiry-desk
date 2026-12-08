"""Back up this environment's databases and keys into backups/<env>-<time>/.
Without --yes it only lists what it would copy. No key, no AI call.
Databases are copied with the SQLite backup call (safe while a service runs).
Every copy is read back and checked by SHA-256 against manifest.json.
With --encrypt the copy is packed into ONE file backups/<name>.aidbak protected by a passphrase you
type (at least 12 characters, never stored: lose it and the backup is gone). The plain copy is then
deleted. Without --encrypt the copies are NOT encrypted: keep them on the USB drive and use BitLocker.
Restore with scripts/restore_backup.py.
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
    if bad:
        sys.exit(1)
    if "--encrypt" in sys.argv:
        import getpass
        from shared.backup_crypto import BadBackup, decrypt_to_folder, encrypt_folder
        phrase = getpass.getpass("Backup passphrase (at least 12 characters, not stored): ")
        if phrase != getpass.getpass("Type it again: "):
            sys.exit("The two passphrases differ. The plain copy was kept.")
        packed, check = target.parent / (target.name + ".aidbak"), target.parent / (target.name + "-check")
        try:
            encrypt_folder(target, packed, phrase)
            decrypt_to_folder(packed, check, phrase)
        except BadBackup as problem:
            sys.exit(f"Not encrypted: {problem}. The plain copy was kept.")
        again = {name: sha(check / name) for name in manifest}
        shutil.rmtree(check)
        if again != manifest:
            sys.exit("The encrypted copy FAILED the check. The plain copy was kept.")
        shutil.rmtree(target)
        print(f"Encrypted backup: {packed} (plain copy deleted). Keep the passphrase safe.")


if __name__ == "__main__":
    main()