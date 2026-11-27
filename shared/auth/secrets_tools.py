"""Password hashing, phone-app codes (TOTP, RFC 6238), and token fingerprints."""

import base64
import hashlib
import hmac
import secrets
import struct

_SCRYPT = {"n": 2**15, "r": 8, "p": 1, "maxmem": 64 * 1024 * 1024, "dklen": 32}
TOTP_STEP = 30


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, **_SCRYPT)
    return salt.hex() + ":" + digest.hex()


def password_matches(password: str, stored: str) -> bool:
    salt, digest = stored.split(":")
    again = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt), **_SCRYPT)
    return hmac.compare_digest(again.hex(), digest)


def new_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii")


def totp_code(secret: str, step: int, digits: int = 6) -> str:
    mac = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    number = struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(number % 10**digits).zfill(digits)


def matching_totp_step(secret: str, code: str, timestamp: float) -> int | None:
    """The time step the code belongs to (one step of clock drift allowed)."""
    now = int(timestamp) // TOTP_STEP
    for step in (now - 1, now, now + 1):
        if hmac.compare_digest(totp_code(secret, step).encode(), code.encode()):
            return step
    return None


def fingerprint(token: str) -> str:
    """Only fingerprints of tokens are stored, never the tokens."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
