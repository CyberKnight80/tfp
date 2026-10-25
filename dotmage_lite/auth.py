"""Request guards (ported from src/api/dependencies/auth.py).

In the original these were FastAPI dependencies resolved from the
`Authorization: Bearer ...` header; here the CLI calls them directly with the
raw token of the currently selected device.
"""

from __future__ import annotations

from datetime import datetime, timezone

from dotmage_lite.calculations import check_device_usable, owner_of
from dotmage_lite.exceptions import (
    InvalidTokenError,
    NotAnOwnerError,
    NotAuthenticatedError,
    RoleForbiddenError,
)
from dotmage_lite.models import Device, User
from dotmage_lite.repositories import DeviceRepository, UserRepository
from dotmage_lite.tokens import sha256_hash


def require_device_token(raw_token: str | None, device_repo: DeviceRepository) -> Device:
    """Require a valid device token."""
    now = datetime.now(timezone.utc)
    if not raw_token:
        raise NotAuthenticatedError()

    token_hash = sha256_hash(raw_token)
    device = device_repo.get_by_token_hash(token_hash)
    if device is None:
        raise InvalidTokenError()
    check_device_usable(device, now)

    device.last_seen_at = now
    return device


# --- Roles (spec B.9, Phase 4) -------------------------------------------
# Roles are authorization over ciphertext, not cryptography (THREAT_MODEL #9).
# A device with no user row predates the team migration — treated as owner.


def acting_user(device: Device, user_repo: UserRepository) -> User | None:
    if device.user_id:
        return user_repo.get_by_id(device.user_id)
    return owner_of(user_repo.list_by_account(device.account_id))


def require_editor(device: Device, user_repo: UserRepository) -> None:
    """Editors and owners may write; viewers are read-only."""
    user = acting_user(device, user_repo)
    if user is not None and user.role == "viewer":
        raise RoleForbiddenError()


def require_owner(device: Device, user_repo: UserRepository) -> None:
    user = acting_user(device, user_repo)
    if user is not None and user.role != "owner":
        raise NotAnOwnerError()
