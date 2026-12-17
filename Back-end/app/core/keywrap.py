"""AES-256-GCM wrapping of per-session capture keys.

The desktop client generates a 32-byte key per session (encrypts local
buffers) and hands it to the backend at registration; the backend wraps it
with the server-side `KEY_ENCRYPTION_KEY` so Phase 3 workers can decrypt
recordings without the raw key ever sitting in the DB or in transit.

Format: base64( nonce(12) || AES-GCM-ciphertext+tag ).
"""
import base64
import os
import string

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings

_hex = set(string.hexdigits)


def _kms_key() -> bytes:
    """Server wrap key: 64-char hex or base64 of 32 bytes, from env."""
    raw = get_settings().key_encryption_key.strip()
    if not raw:
        raise ValueError("KEY_ENCRYPTION_KEY not configured")
    key = bytes.fromhex(raw) if len(raw) == 64 and set(raw.lower()) <= _hex \
        else base64.b64decode(raw)
    if len(key) != 32:
        raise ValueError("KEY_ENCRYPTION_KEY must be 32 bytes (64 hex chars or base64)")
    return key


def wrap_session_key(key: bytes) -> str:
    """Wrap a raw 32-byte session key. Returns a base64 string for storage."""
    if len(key) != 32:
        raise ValueError("session key must be 32 bytes")
    nonce = os.urandom(12)
    ct = AESGCM(_kms_key()).encrypt(nonce, key, None)
    return base64.b64encode(nonce + ct).decode("ascii")


def unwrap_session_key(wrapped: str) -> bytes:
    """Inverse of wrap_session_key. Returns the raw 32-byte session key."""
    blob = base64.b64decode(wrapped.encode("ascii"))
    nonce, ct = blob[:12], blob[12:]
    return AESGCM(_kms_key()).decrypt(nonce, ct, None)
