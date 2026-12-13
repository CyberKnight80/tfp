"""Who may do what: token lifetime, device checks, request actor."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from operator import attrgetter
from typing import Iterable, Sequence

from dotmage_lite.domain.query import find_where
from dotmage_lite.exceptions import (
    DeviceRevokedError,
    DeviceScopeError,
    EnrollmentTokenExpiredError,
    EnrollmentTokenRevokedError,
    NotAnOwnerError,
    RoleForbiddenError,
    TokenExpiredError,
)
from dotmage_lite.models import Actor, Device, User

_TTL_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400}


def parse_ttl(value: str) -> timedelta:
    """`"90"`, `"15m"`, `"2 h"`, `"7D"` -> timedelta.

    Replaces two different copies from the original: device_service returned
    seconds (regex, allowed a space, no upper case), user_service returned a
    timedelta (endswith, allowed upper case, no space). This one accepts both.
    """
    m = re.fullmatch(r"(\d+)\s*([smhd]?)", value.strip().lower())
    if not m:
        raise ValueError(f"bad ttl '{value}': expected a number with optional s/m/h/d")
    amount, unit = int(m.group(1)), m.group(2) or "s"
    return timedelta(seconds=amount * _TTL_UNITS[unit])


def check_device_usable(device: Device, now: datetime) -> None:
    if device.revoked_at is not None:
        raise DeviceRevokedError()
    if device.token_expires_at < now:
        raise TokenExpiredError()


def check_enrollment_token(enroll_device: Device, now: datetime) -> None:
    if enroll_device.revoked_at is not None:
        raise EnrollmentTokenRevokedError()
    if enroll_device.token_expires_at < now:
        raise EnrollmentTokenExpiredError()


def check_device_scope(device: Device, app_name: str, env_name: str | None = None) -> None:
    """Raise DeviceScopeError if device is scoped and doesn't match the request."""
    if device.allowed_app is not None and device.allowed_app != app_name:
        raise DeviceScopeError()
    if device.allowed_env is not None and env_name is not None and device.allowed_env != env_name:
        raise DeviceScopeError()


def actor_of(device: Device) -> Actor:
    return Actor(account_id=device.account_id, device_id=device.id, user_id=device.user_id)


def is_active_owner(user: User) -> bool:
    return user.role == "owner" and user.status == "active"


def owner_of(users: Iterable[User]) -> User | None:
    """The earliest active owner."""
    owners = filter(is_active_owner, users)
    return min(owners, key=attrgetter("created_at"), default=None)


def acting_user(user_id: str | None, users: Sequence[User]) -> User | None:
    """Whose behalf a device acts on: its user, or the owner for a legacy
    (pre-team) device. Was copied three times: auth.acting_user,
    UserService._acting_user and inline in RotationService.complete."""
    user = find_where(users, id=user_id) if user_id else None
    return user or owner_of(users)


def check_role(user: User | None, required_role: str) -> None:
    """`editor`: owners and editors may write, viewers are read-only.
    `owner`: owners only. A device without a user row is treated as owner."""
    if user is None:
        return
    if required_role == "editor" and user.role == "viewer":
        raise RoleForbiddenError()
    if required_role == "owner" and user.role != "owner":
        raise NotAnOwnerError()
