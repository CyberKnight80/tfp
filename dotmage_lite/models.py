"""Domain entities for dotMage (ported from the SQLAlchemy models of dotMage/server).

Every row of the original SQLite schema becomes one immutable value
(`frozen=True`). A real-world entity is identified by its `id`; the repository
keeps exactly one *current* value per id. Changing an entity means building a
new value with `dataclasses.replace` and saving it (copy-on-write): any value
already handed out stays a consistent snapshot and can be shared freely.

Timestamps have no default: the time is always passed in explicitly (see
constructors.py), there is no hidden `datetime.now()` here.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime


def _new_uuid() -> str:
    return str(uuid.uuid4())


@dataclass(frozen=True)
class Actor:
    """Who performs a request — all a service needs to know about the caller."""

    account_id: str
    device_id: str | None
    user_id: str | None


@dataclass(frozen=True)
class Account:
    """The vault itself: one per server instance."""

    bootstrap_secret_hash: str
    created_at: datetime
    id: str = field(default_factory=_new_uuid)
    bootstrap_used: bool = False
    # AK rotation (spec L): key generation + in-progress state.
    current_key_gen: int = 1
    rotation_new_gen: int | None = None


@dataclass(frozen=True)
class App:
    account_id: str
    name: str
    created_at: datetime
    updated_at: datetime
    id: str = field(default_factory=_new_uuid)


@dataclass(frozen=True)
class Environment:
    app_id: str
    name: str
    created_at: datetime
    updated_at: datetime
    id: str = field(default_factory=_new_uuid)
    latest_rev: int = 0
    protected: bool = False


@dataclass(frozen=True)
class Revision:
    """One encrypted snapshot of an environment's .env file."""

    environment_id: str
    rev_number: int
    blob: str
    device_id: str
    created_at: datetime
    content_hash: str | None = None
    parent_rev: int | None = None
    rollback_of: int | None = None
    # AK generation this blob is encrypted with (spec L.0).
    key_gen: int = 1
    id: str = field(default_factory=_new_uuid)


@dataclass(frozen=True)
class Device:
    account_id: str
    name: str
    token_hash: str
    token_expires_at: datetime
    created_at: datetime
    id: str = field(default_factory=_new_uuid)
    refresh_hash: str | None = None
    last_seen_at: datetime | None = None
    revoked_at: datetime | None = None
    allowed_app: str | None = None
    allowed_env: str | None = None
    # Team mode (spec E.9): which user this device belongs to.
    user_id: str | None = None


@dataclass(frozen=True)
class AuditLog:
    account_id: str
    action: str
    created_at: datetime
    device_id: str | None = None
    app_name: str | None = None
    env_name: str | None = None
    rev_number: int | None = None
    meta: str | None = None
    # Team mode (spec E.9): acting user, when known.
    user_id: str | None = None
    id: str = field(default_factory=_new_uuid)


@dataclass(frozen=True)
class User:
    """Team member (spec E.9). A fresh account = one owner user."""

    account_id: str
    name: str
    created_at: datetime
    role: str = "owner"
    status: str = "active"
    key_gen: int = 1
    id: str = field(default_factory=_new_uuid)
    removed_at: datetime | None = None


@dataclass(frozen=True)
class Invitation:
    """Pending team invitation with the sealed AK (spec K.1/E.9)."""

    account_id: str
    name: str
    redeem_hash: str
    expires_at: datetime
    created_at: datetime
    role: str = "editor"
    sealed_ak: str | None = None
    key_gen: int = 1
    status: str = "pending"
    created_by: str | None = None
    id: str = field(default_factory=_new_uuid)
