"""Token generation and hashing helpers (ported as is from src/core/auth/tokens.py)."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from typing import Callable


def sha256_hash(value: str) -> str:
    """Return the SHA-256 hex digest of *value*."""
    return hashlib.sha256(value.encode()).hexdigest()


def generate_device_token() -> tuple[str, str]:
    """Return (raw_token, sha256_hash)."""
    raw = f"dmage_dtok_{secrets.token_hex(32)}"
    return raw, sha256_hash(raw)


def generate_refresh_token() -> tuple[str, str]:
    """Return (raw_token, sha256_hash)."""
    raw = f"dmage_rtok_{secrets.token_hex(32)}"
    return raw, sha256_hash(raw)


def generate_enrollment_token() -> tuple[str, str]:
    """Return (raw_token, sha256_hash)."""
    raw = f"dmage_etok_{secrets.token_hex(32)}"
    return raw, sha256_hash(raw)


def generate_bootstrap_secret() -> str:
    return secrets.token_urlsafe(9)


@dataclass(frozen=True)
class TokenGenerator:
    """Randomness as an explicit dependency: services get it in the constructor,
    tests can pass a deterministic one."""

    device: Callable[[], tuple[str, str]] = generate_device_token
    refresh: Callable[[], tuple[str, str]] = generate_refresh_token
    enrollment: Callable[[], tuple[str, str]] = generate_enrollment_token
    bootstrap: Callable[[], str] = generate_bootstrap_secret
