"""Runtime settings (was pydantic BaseSettings read from env vars)."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache


@dataclass
class Settings:
    token_ttl_seconds: int = 30 * 24 * 3600
    mode: str = "team"


@lru_cache
def get_settings() -> Settings:
    return Settings()
