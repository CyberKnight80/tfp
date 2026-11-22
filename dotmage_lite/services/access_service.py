"""Request authorization (ported from src/api/dependencies/auth.py).

In the original these were FastAPI dependencies resolved from the
`Authorization: Bearer ...` header. One request is one call: the time it
happens at and who makes it.
"""

from __future__ import annotations

from datetime import datetime
from typing import Callable

from dotmage_lite.domain.access import (
    acting_user,
    actor_of,
    check_device_scope,
    check_device_usable,
    check_role,
)
from dotmage_lite.domain.query import required
from dotmage_lite.domain.updates import seen
from dotmage_lite.exceptions import InvalidTokenError, NotAuthenticatedError
from dotmage_lite.models import Actor, Device, User
from dotmage_lite.repositories import Repository
from dotmage_lite.tokens import sha256_hash


class AccessService:
    def __init__(
        self,
        devices: Repository[Device],
        users: Repository[User],
        clock: Callable[[], datetime],
    ) -> None:
        self.devices = devices
        self.users = users
        self.clock = clock

    def authorize(
        self,
        token: str | None,
        *,
        role: str | None = None,
        scope: tuple[str, str] | None = None,
    ) -> tuple[Actor, datetime]:
        now = self.clock()
        device = self._authenticate(token, now)
        if role is not None:
            self._require_role(device, role)
        if scope is not None:
            check_device_scope(device, *scope)
        return actor_of(device), now

    def _authenticate(self, raw_token: str | None, now: datetime) -> Device:
        """Require a valid device token; record when the device was last seen."""
        if not raw_token:
            raise NotAuthenticatedError()
        device = required(self.devices.find(token_hash=sha256_hash(raw_token)), InvalidTokenError())
        check_device_usable(device, now)
        return self.devices.save(seen(device, now))

    def _require_role(self, device: Device, role: str) -> None:
        """Roles (spec B.9): authorization over ciphertext, not cryptography."""
        team = self.users.filter(account_id=device.account_id, order_by="created_at")
        check_role(acting_user(device.user_id, team), role)
