"""Runtime settings (was pydantic BaseSettings read from env vars)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class Settings:
    token_ttl_seconds: int = 30 * 24 * 3600
    mode: str = "team"


def utc_now() -> datetime:
    """The only place that reads the system clock; injected into Api."""
    return datetime.now(timezone.utc)
