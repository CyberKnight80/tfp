"""Request guards (ported from src/api/dependencies/auth.py).

In the original these were FastAPI dependencies resolved from the
`Authorization: Bearer ...` header; here the CLI calls them directly with the
raw token of the currently selected device.
"""

from __future__ import annotations

from datetime import datetime, timezone

from dotmage_lite.exceptions import (
    DeviceRevokedError,
    DeviceScopeError,
    InvalidTokenError,
    NotAnOwnerError,
    NotAuthenticatedError,
    RoleForbiddenError,
    TokenExpiredError,
)
from dotmage_lite.models import Device, User
from dotmage_lite.repositories import DeviceRepository, UserRepository
from dotmage_lite.tokens import sha256_hash


def require_device_token(raw_token: str | None, device_repo: DeviceRepository) -> Device:
    """Require a valid device token."""
    if not raw_token:
        raise NotAuthenticatedError()

    token_hash = sha256_hash(raw_token)
    device = device_repo.get_by_token_hash(token_hash)
    if device is None:
        raise InvalidTokenError()
    if device.revoked_at is not None:
        raise DeviceRevokedError()

    now = datetime.now(timezone.utc)
    if device.token_expires_at < now:
        raise TokenExpiredError()

    device.last_seen_at = now
    return device


def check_device_scope(device: Device, app_name: str, env_name: str | None = None) -> None:
    """Raise DeviceScopeError if device is scoped and doesn't match the request."""
    if device.allowed_app is not None and device.allowed_app != app_name:
        raise DeviceScopeError()
    if device.allowed_env is not None and env_name is not None and device.allowed_env != env_name:
        raise DeviceScopeError()


# --- Roles (spec B.9, Phase 4) -------------------------------------------
# Roles are authorization over ciphertext, not cryptography (THREAT_MODEL #9).
# A device with no user row predates the team migration — treated as owner.


def acting_user(device: Device, user_repo: UserRepository) -> User | None:
    if device.user_id:
        return user_repo.get_by_id(device.user_id)
    return user_repo.owner_of(device.account_id)


def require_editor(device: Device, user_repo: UserRepository) -> None:
    """Editors and owners may write; viewers are read-only."""
    user = acting_user(device, user_repo)
    if user is not None and user.role == "viewer":
        raise RoleForbiddenError()


def require_owner(device: Device, user_repo: UserRepository) -> None:
    user = acting_user(device, user_repo)
    if user is not None and user.role != "owner":
        raise NotAnOwnerError()
