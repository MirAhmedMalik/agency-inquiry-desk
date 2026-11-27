"""Fail if any file Git would store looks like it contains a secret."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Only names with versions, and fingerprints of sheet words. A test checks the second.
SKIP = ("requirements.lock", "data/catalog/sheets.lock.json")


def git_files() -> list[str]:
    """Tracked files plus new files that are not ignored."""
    out = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, check=True, capture_output=True,
    ).stdout.decode("utf-8")
    return [f for f in out.split("\0") if f and f not in SKIP and (ROOT / f).is_file()]


def scan(files: list[str], cwd: Path = ROOT) -> int:
    if not files:
        print("Secret scan: no files to check.")
        return 1  # an empty scan must never look like a pass
    command = [sys.executable, "-m", "detect_secrets.pre_commit_hook", "--", *files]
    return subprocess.run(command, cwd=cwd).returncode


if __name__ == "__main__":
    code = scan(git_files())
    print("Secret scan: clean." if code == 0 else "Secret scan: FAILED.")
    sys.exit(code)
