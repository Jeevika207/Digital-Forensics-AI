"""Real SHA-256 hashing and AES-256-GCM authenticated encryption.

Key management rules:
- Uses a persistent 256-bit master key stored in a protected local directory
  separate from the encrypted evidence vault (or supplied via FORENSIGHT_MASTER_KEY_B64).
- Never regenerates a different master key on restart.
- Never exposes key bytes through API responses or logs.
- Generates a fresh cryptographically random 96-bit (12-byte) nonce per encryption.
- Stores ciphertext as: MAGIC (6 bytes) | VERSION (1 byte) | NONCE (12 bytes) | CIPHERTEXT+TAG.
"""

from __future__ import annotations

import base64
import hashlib
import os
import secrets
import stat
from dataclasses import dataclass
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import get_settings

ENVELOPE_MAGIC = b"FSAI01"
ENVELOPE_VERSION = b"\x01"
NONCE_SIZE = 12
HEADER_SIZE = len(ENVELOPE_MAGIC) + len(ENVELOPE_VERSION) + NONCE_SIZE


class DecryptionError(Exception):
    """Raised when encrypted evidence fails authentication or format checks."""


@dataclass(frozen=True)
class EncryptionResult:
    ciphertext_envelope: bytes
    nonce_hex: str
    key_id: str
    algorithm: str = "AES-256-GCM"


def compute_sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


class KeyManager:
    """Loads or initializes the persistent 256-bit AES-GCM master key."""

    def __init__(self, key_file: Path | None = None) -> None:
        settings = get_settings()
        self._key_file = key_file or settings.resolve_path(settings.master_key_file)
        self._key_bytes: bytes | None = None

    def get_key(self) -> bytes:
        if self._key_bytes is not None:
            return self._key_bytes

        settings = get_settings()
        env_b64 = settings.forensight_master_key_b64 or os.getenv("FORENSIGHT_MASTER_KEY_B64")
        if env_b64:
            raw = base64.b64decode(env_b64.strip())
            if len(raw) != 32:
                raise ValueError("FORENSIGHT_MASTER_KEY_B64 must decode to exactly 32 bytes (256 bits).")
            self._key_bytes = raw
            return raw

        self._key_file.parent.mkdir(parents=True, exist_ok=True)
        if self._key_file.exists():
            content = self._key_file.read_text(encoding="utf-8").strip()
            raw = base64.b64decode(content)
            if len(raw) != 32:
                raise ValueError(
                    f"Existing master key at {self._key_file} is invalid length ({len(raw)} bytes). "
                    "Refusing to overwrite to prevent losing access to encrypted evidence."
                )
            self._key_bytes = raw
            return raw

        # First-run initialization: generate a cryptographically secure 256-bit key
        raw = secrets.token_bytes(32)
        encoded = base64.b64encode(raw).decode("ascii")
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        try:
            fd = os.open(str(self._key_file), flags, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(encoded)
        except FileExistsError:
            # Another worker initialized the key concurrently; load it.
            content = self._key_file.read_text(encoding="utf-8").strip()
            raw = base64.b64decode(content)
            if len(raw) != 32:
                raise ValueError("Master key file is corrupted.")

        try:
            os.chmod(self._key_file, stat.S_IRUSR | stat.S_IWUSR)
        except OSError:
            pass

        self._key_bytes = raw
        return raw

    def get_key_id(self) -> str:
        """Non-secret key identifier (truncated SHA-256 fingerprint of key)."""
        key = self.get_key()
        return f"AES256-{hashlib.sha256(key).hexdigest()[:12].upper()}"


_key_manager = KeyManager()


def get_key_manager() -> KeyManager:
    return _key_manager


def encrypt_evidence_bytes(
    plaintext: bytes,
    associated_data: bytes | None = None,
    key_manager: KeyManager | None = None,
) -> EncryptionResult:
    """Encrypts original evidence bytes with AES-256-GCM and a fresh random nonce."""
    km = key_manager or get_key_manager()
    key = km.get_key()
    aesgcm = AESGCM(key)
    nonce = secrets.token_bytes(NONCE_SIZE)
    ciphertext = aesgcm.encrypt(nonce, plaintext, associated_data)
    envelope = ENVELOPE_MAGIC + ENVELOPE_VERSION + nonce + ciphertext
    return EncryptionResult(
        ciphertext_envelope=envelope,
        nonce_hex=nonce.hex(),
        key_id=km.get_key_id(),
    )


def decrypt_evidence_bytes(
    envelope: bytes,
    associated_data: bytes | None = None,
    key_manager: KeyManager | None = None,
) -> bytes:
    """Authenticates and decrypts an AES-256-GCM evidence envelope."""
    if len(envelope) < HEADER_SIZE + 16:
        raise DecryptionError("Encrypted evidence file is truncated or corrupted.")

    magic = envelope[: len(ENVELOPE_MAGIC)]
    version = envelope[len(ENVELOPE_MAGIC) : len(ENVELOPE_MAGIC) + 1]
    if magic != ENVELOPE_MAGIC or version != ENVELOPE_VERSION:
        raise DecryptionError("Unrecognized encryption envelope format or version.")

    nonce_start = len(ENVELOPE_MAGIC) + 1
    nonce = envelope[nonce_start : nonce_start + NONCE_SIZE]
    ciphertext = envelope[nonce_start + NONCE_SIZE :]

    km = key_manager or get_key_manager()
    key = km.get_key()
    aesgcm = AESGCM(key)
    try:
        return aesgcm.decrypt(nonce, ciphertext, associated_data)
    except InvalidTag as exc:
        raise DecryptionError(
            "AES-256-GCM authentication tag verification failed. "
            "The encrypted file may have been tampered with or corrupted."
        ) from exc
    except Exception as exc:
        raise DecryptionError(f"Decryption failed: {exc}") from exc


def write_encrypted_file(target_path: Path, envelope: bytes) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(target_path.suffix + ".part")
    tmp_path.write_bytes(envelope)
    tmp_path.replace(target_path)
