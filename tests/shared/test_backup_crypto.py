"""Free tests: an encrypted backup opens only with the passphrase and only if it is intact."""

import io
import os
import zipfile

import pytest

from shared.backup_crypto import MAGIC, BadBackup, _box, decrypt_to_folder, encrypt_folder

PHRASE = "fake-test-passphrase-1"  # pragma: allowlist secret


def make_folder(tmp_path):
    folder = tmp_path / "plain"
    (folder / "sub").mkdir(parents=True)
    (folder / "main.db").write_bytes(b"database bytes")
    (folder / "sub" / "audit.key").write_bytes(b"key bytes")
    return folder


def test_round_trip_and_nothing_readable_in_the_file(tmp_path):
    packed = encrypt_folder(make_folder(tmp_path), tmp_path / "b.aidbak", PHRASE)
    raw = packed.read_bytes()
    assert raw.startswith(MAGIC) and b"database bytes" not in raw and b"key bytes" not in raw
    out = decrypt_to_folder(packed, tmp_path / "out", PHRASE)
    assert (out / "main.db").read_bytes() == b"database bytes"
    assert (out / "sub" / "audit.key").read_bytes() == b"key bytes"


def test_wrong_passphrase_and_changed_file_are_refused(tmp_path):
    packed = encrypt_folder(make_folder(tmp_path), tmp_path / "b.aidbak", PHRASE)
    with pytest.raises(BadBackup, match="wrong passphrase"):
        decrypt_to_folder(packed, tmp_path / "out1", PHRASE + "x")
    raw = bytearray(packed.read_bytes())
    raw[-5] ^= 0x01
    packed.write_bytes(bytes(raw))
    with pytest.raises(BadBackup, match="wrong passphrase|changed"):
        decrypt_to_folder(packed, tmp_path / "out2", PHRASE)


def test_short_passphrase_and_foreign_files_are_refused(tmp_path):
    folder = make_folder(tmp_path)
    with pytest.raises(BadBackup, match="at least"):
        encrypt_folder(folder, tmp_path / "b.aidbak", "short")
    other = tmp_path / "other.aidbak"
    other.write_bytes(b"not a backup at all, just some bytes")
    with pytest.raises(BadBackup, match="not an encrypted backup"):
        decrypt_to_folder(other, tmp_path / "out", PHRASE)


def test_a_file_name_that_escapes_the_folder_is_refused(tmp_path):
    salt = os.urandom(16)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("../evil.txt", "x")
    evil = tmp_path / "evil.aidbak"
    evil.write_bytes(MAGIC + salt + _box(PHRASE, salt).encrypt(buffer.getvalue()))
    with pytest.raises(BadBackup, match="unsafe"):
        decrypt_to_folder(evil, tmp_path / "out", PHRASE)
    assert not (tmp_path / "evil.txt").exists()


def test_it_does_not_write_into_a_folder_that_already_has_files(tmp_path):
    packed = encrypt_folder(make_folder(tmp_path), tmp_path / "b.aidbak", PHRASE)
    busy = tmp_path / "busy"
    busy.mkdir()
    (busy / "x.txt").write_text("x")
    with pytest.raises(BadBackup, match="not empty"):
        decrypt_to_folder(packed, busy, PHRASE)