"""Encryption at rest for patient data (HIPAA 45 CFR 164.312(a)(2)(iv)).

Every PHI field is encrypted with AES-256-GCM before it is written to SQLite. Each value is
bound to its row and column through GCM's associated data, so a ciphertext copied into
another row or field fails to decrypt. Separate subkeys are derived (HKDF-SHA256) for field
encryption and for the audit log's HMAC chain.
"""

from __future__ import annotations

import base64
import logging
import os
import stat
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

log = logging.getLogger("quillbird")

PREFIX = "enc:v1:"
KEY_BYTES = 32


class KeyError_(RuntimeError):
    """The master key is missing, malformed or unreadable."""


class DecryptionError(RuntimeError):
    pass


def _derive(master: bytes, purpose: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=purpose).derive(master)


class Keyring:
    """Holds the subkeys derived from the master key."""

    def __init__(self, master: bytes) -> None:
        if len(master) != KEY_BYTES:
            raise KeyError_("The encryption key must be exactly 32 bytes (base64-encoded).")
        self.field = FieldCipher(_derive(master, b"quillbird/v1/fields"))
        self.audit_key = _derive(master, b"quillbird/v1/audit-hmac")


class FieldCipher:
    def __init__(self, key: bytes) -> None:
        self._aes = AESGCM(key)

    def encrypt(self, plaintext: str, aad: str) -> str:
        # Empty values stay empty, so "has a note" can be computed without decrypting.
        if not plaintext:
            return ""
        nonce = os.urandom(12)
        ct = self._aes.encrypt(nonce, plaintext.encode(), aad.encode())
        return PREFIX + base64.urlsafe_b64encode(nonce + ct).decode()

    def decrypt(self, value: str, aad: str) -> str:
        if not value:
            return ""
        if not is_encrypted(value):
            return value  # legacy plaintext from before encryption; re-encrypted at startup
        try:
            raw = base64.urlsafe_b64decode(value[len(PREFIX) :])
            return self._aes.decrypt(raw[:12], raw[12:], aad.encode()).decode()
        except (InvalidTag, ValueError) as e:
            raise DecryptionError(
                "Could not decrypt stored data. Is QUILLBIRD_ENCRYPTION_KEY the key this "
                "database was created with?"
            ) from e


def is_encrypted(value: str) -> bool:
    return value.startswith(PREFIX)


def generate_key() -> str:
    return base64.urlsafe_b64encode(os.urandom(KEY_BYTES)).decode()


def _decode_key(text: str, source: str) -> bytes:
    try:
        key = base64.urlsafe_b64decode(text.strip())
    except ValueError as e:
        raise KeyError_(f"{source} is not valid base64.") from e
    if len(key) != KEY_BYTES:
        raise KeyError_(f"{source} must decode to exactly {KEY_BYTES} bytes.")
    return key


def load_master_key(env_key: str | None, key_file: Path) -> bytes:
    """Load the master key from the environment, or from (or into) a 0600 key file."""
    if env_key:
        return _decode_key(env_key, "QUILLBIRD_ENCRYPTION_KEY")

    if key_file.exists():
        mode = key_file.stat().st_mode
        if mode & (stat.S_IRWXG | stat.S_IRWXO):
            log.warning(
                "Key file %s is readable by other users; run: chmod 600 %s", key_file, key_file
            )
        return _decode_key(key_file.read_text(), f"Key file {key_file}")

    key_file.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(generate_key() + "\n")
    log.warning(
        "Created a new encryption key at %s. BACK IT UP: without it, stored notes cannot be "
        "recovered. For stronger protection, move it off this disk and set "
        "QUILLBIRD_ENCRYPTION_KEY instead.",
        key_file,
    )
    return _decode_key(key_file.read_text(), f"Key file {key_file}")
