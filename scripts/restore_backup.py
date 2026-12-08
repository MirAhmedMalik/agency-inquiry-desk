"""Decrypt a backup made by `backup.py --yes --encrypt` into a NEW folder. No key, no AI call.
Usage: python scripts/restore_backup.py backups/<name>.aidbak
Then check the result: python scripts/verify_backup.py backups/<name>-restored
"""

import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shared.backup_crypto import BadBackup, decrypt_to_folder  # noqa: E402


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("Usage: python scripts/restore_backup.py backups/<name>.aidbak")
    source = Path(sys.argv[1])
    out = source.with_name(source.name.removesuffix(".aidbak") + "-restored")
    try:
        decrypt_to_folder(source, out, getpass.getpass("Backup passphrase: "))
    except (BadBackup, OSError) as problem:
        sys.exit(f"Not restored: {problem}")
    print(f"Decrypted to {out}. Check it with: python scripts/verify_backup.py {out}")


if __name__ == "__main__":
    main()