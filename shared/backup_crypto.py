"""Encrypt a backup folder into ONE file with a passphrase (spec 16.2: backups are encrypted).

The passphrase is never stored. File = MAGIC + 16-byte salt + a Fernet token of a zip of the folder.
Without the passphrase the backup cannot be opened, so keep the passphrase safe.
"""

import base64
import hashlib
import io
import os
import zipfile
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

MAGIC = b"AIDBAK1\n"
_SCRYPT = {"n": 2**15, "r": 8, "p": 1, "maxmem": 64 * 1024 * 1024, "dklen": 32}
MIN_LENGTH = 12


class BadBackup(Exception):
    """The passphrase is weak or wrong, or the file is not an intact encrypted backup."""


def _box(passphrase: str, salt: bytes) -> Fernet:
    if len(passphrase) < MIN_LENGTH:
        raise BadBackup(f"the passphrase must have at least {MIN_LENGTH} characters")
    key = hashlib.scrypt(passphrase.encode("utf-8"), salt=salt, **_SCRYPT)
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt_folder(folder: Path, target: Path, passphrase: str) -> Path:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(folder).as_posix())
    salt = os.urandom(16)
    target.write_bytes(MAGIC + salt + _box(passphrase, salt).encrypt(buffer.getvalue()))
    return target


def decrypt_to_folder(source: Path, out: Path, passphrase: str) -> Path:
    raw = source.read_bytes()
    head = len(MAGIC) + 16
    if not raw.startswith(MAGIC) or len(raw) <= head:
        raise BadBackup("this is not an encrypted backup")
    try:
        data = _box(passphrase, raw[len(MAGIC):head]).decrypt(raw[head:])
    except InvalidToken:
        raise BadBackup("wrong passphrase, or the file was changed") from None
    if out.exists() and any(out.iterdir()):
        raise BadBackup("the output folder is not empty")
    base = out.resolve()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for name in archive.namelist():
            if base not in (base / name).resolve().parents:
                raise BadBackup("unsafe file name inside the backup")
        out.mkdir(parents=True, exist_ok=True)
        archive.extractall(out)
    return out