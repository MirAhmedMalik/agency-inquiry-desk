"""Ed25519 keys. Each sender has its own private key; receivers use only public
keys, so a receiver cannot forge a sender's message.
"""

from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from shared.a2a.messages import BACK, FRONT, MANAGEMENT

PARTIES = (FRONT, BACK, MANAGEMENT)


def create_keys(folder: Path) -> None:
    """One key pair per party. Existing keys are kept."""
    folder.mkdir(parents=True, exist_ok=True)
    for party in PARTIES:
        private_file = folder / f"{party}.key"
        if private_file.exists():
            continue
        key = Ed25519PrivateKey.generate()
        private_file.write_bytes(key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption()))
        (folder / f"{party}.pub").write_bytes(key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))


def load_private(folder: Path, party: str):
    return serialization.load_pem_private_key((folder / f"{party}.key").read_bytes(), None)


def load_publics(folder: Path) -> dict:
    return {p: serialization.load_pem_public_key((folder / f"{p}.pub").read_bytes())
            for p in PARTIES}
