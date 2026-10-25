"""Client-side encryption of env blobs (from dotmage-python SDK, core/crypto/blob.py).

!!! Teaching stand-in. The real SDK uses XChaCha20-Poly1305 + Argon2id (PyNaCl).
To keep this project dependency-free, the AEAD is replaced by a SHA-256 keystream
XOR + truncated HMAC tag. The envelope format and the content-hash rules are the
same as in the SDK. Do NOT use this for real secrets.

Envelope: ``version(1 byte) || nonce(16) || ciphertext || tag(16)``, base64 encoded.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets

BLOB_VERSION = 1
NONCE_BYTES = 16
TAG_BYTES = 16


class DecryptionError(Exception):
    pass


class ContentIntegrityError(Exception):
    pass


def generate_account_key() -> bytes:
    return secrets.token_bytes(32)


def canonical_bytes(data: dict[str, str]) -> bytes:
    """Serialise an env dict to canonical JSON bytes (sorted keys, compact, UTF-8)."""
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )


def content_hash(data: dict[str, str]) -> str:
    """Return the SHA-256 hex digest of the canonical plaintext for ``data``."""
    return hashlib.sha256(canonical_bytes(data)).hexdigest()


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        out += hashlib.sha256(key + nonce + counter.to_bytes(8, "big")).digest()
        counter += 1
    return bytes(out[:length])


def _seal(key: bytes, plaintext: bytes) -> bytes:
    nonce = secrets.token_bytes(NONCE_BYTES)
    ciphertext = bytes(a ^ b for a, b in zip(plaintext, _keystream(key, nonce, len(plaintext))))
    tag = hmac.new(key, nonce + ciphertext, hashlib.sha256).digest()[:TAG_BYTES]
    return bytes([BLOB_VERSION]) + nonce + ciphertext + tag


def _open(key: bytes, envelope: bytes) -> bytes:
    if len(envelope) < 1 + NONCE_BYTES + TAG_BYTES or envelope[0] != BLOB_VERSION:
        raise DecryptionError("unsupported or truncated envelope")
    nonce = envelope[1 : 1 + NONCE_BYTES]
    ciphertext = envelope[1 + NONCE_BYTES : -TAG_BYTES]
    tag = envelope[-TAG_BYTES:]
    expected = hmac.new(key, nonce + ciphertext, hashlib.sha256).digest()[:TAG_BYTES]
    if not hmac.compare_digest(tag, expected):
        raise DecryptionError("authentication failed (wrong key or tampered data)")
    return bytes(a ^ b for a, b in zip(ciphertext, _keystream(key, nonce, len(ciphertext))))


def encrypt_blob(account_key: bytes, data: dict[str, str]) -> tuple[str, str]:
    """Encrypt ``data`` under the account key. Returns ``(blob, content_hash)``."""
    plaintext = canonical_bytes(data)
    envelope = _seal(account_key, plaintext)
    return base64.b64encode(envelope).decode(), hashlib.sha256(plaintext).hexdigest()


def decrypt_blob(account_key: bytes, blob: str) -> dict[str, str]:
    """Decrypt a stored ``blob`` back into an env dict."""
    plaintext = _open(account_key, base64.b64decode(blob))
    loaded = json.loads(plaintext.decode("utf-8"))
    return {str(k): str(v) for k, v in loaded.items()}


def verify_content_hash(data: dict[str, str], expected: str | None) -> None:
    if expected is None:
        return
    actual = content_hash(data)
    if actual != expected:
        raise ContentIntegrityError(f"content hash mismatch (expected {expected}, got {actual})")


def seal_account_key(account_key: bytes, redeem_secret: str) -> str:
    """Seal the AK for an invitee: only the holder of the redeem secret can open it."""
    key = hashlib.sha256(("dotmage-invite:" + redeem_secret).encode()).digest()
    return base64.b64encode(_seal(key, account_key)).decode()


def open_sealed_account_key(sealed: str, redeem_secret: str) -> bytes:
    key = hashlib.sha256(("dotmage-invite:" + redeem_secret).encode()).digest()
    return _open(key, base64.b64decode(sealed))
