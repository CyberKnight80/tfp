"""Request guards (ported from src/api/dependencies/auth.py).

In the original these were FastAPI dependencies resolved from the
`Authorization: Bearer ...` header; here `Api` calls them directly with the
raw token of the current device and the request time.
"""

from __future__ import annotations

from datetime import datetime

from dotmage_lite.domain.access import acting_user, check_device_usable, check_role
from dotmage_lite.domain.query import required
from dotmage_lite.domain.updates import seen
from dotmage_lite.exceptions import InvalidTokenError, NotAuthenticatedError
from dotmage_lite.models import Device, User
from dotmage_lite.repositories import Repository
from dotmage_lite.tokens import sha256_hash


def require_device_token(raw_token: str | None, devices: Repository[Device], now: datetime) -> Device:
    """Require a valid device token; record when the device was last seen."""
    if not raw_token:
        raise NotAuthenticatedError()
    device = required(devices.find(token_hash=sha256_hash(raw_token)), InvalidTokenError())
    check_device_usable(device, now)
    return devices.save(seen(device, now))


def require_role(device: Device, users: Repository[User], role: str) -> None:
    """Roles (spec B.9): authorization over ciphertext, not cryptography."""
    team = users.filter(account_id=device.account_id, order_by="created_at")
    check_role(acting_user(device.user_id, team), role)
