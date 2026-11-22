"""Device enrollment / token business logic."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from functools import partial

from dotmage_lite.audit import AuditAction
from dotmage_lite.constructors import audit_event, new_device
from dotmage_lite.domain.access import actor_of, check_enrollment_token, owner_of
from dotmage_lite.domain.query import required
from dotmage_lite.domain.updates import revoked
from dotmage_lite.domain.views import credentials_to_dict
from dotmage_lite.exceptions import (
    AccountNotFoundError,
    InvalidBootstrapError,
    InvalidEnrollmentTokenError,
)
from dotmage_lite.models import Device, User
from dotmage_lite.repositories import AccountRepository, AuditRepository, Repository
from dotmage_lite.services.common import issue_device
from dotmage_lite.tokens import TokenGenerator, sha256_hash


class AuthService:
    def __init__(
        self,
        accounts: AccountRepository,
        devices: Repository[Device],
        users: Repository[User],
        audit: AuditRepository,
        tokens: TokenGenerator,
        token_ttl: timedelta,
    ) -> None:
        self.accounts = accounts
        self.devices = devices
        self.users = users
        self.audit = audit
        self.tokens = tokens
        self.token_ttl = token_ttl

    def _owner_id(self, account_id: str) -> str | None:
        owner = owner_of(self.users.filter(account_id=account_id, order_by="created_at"))
        return owner.id if owner else None

    def _register(self, account_id: str, name: str, user_id: str | None, now: datetime) -> dict:
        device, raw_token, raw_refresh = issue_device(
            self.tokens, self.devices,
            partial(new_device, account_id, name,
                    expires_at=now + self.token_ttl, user_id=user_id, now=now),
        )
        self.audit.save(audit_event(AuditAction.DEVICE_REGISTERED, actor_of(device), now=now))
        return credentials_to_dict(device, raw_token, raw_refresh)

    def register_device(self, enrollment_token: str, device_name: str, *, now: datetime) -> dict:
        enroll_device = required(
            self.devices.find(token_hash=sha256_hash(enrollment_token)),
            InvalidEnrollmentTokenError(),
        )
        check_enrollment_token(enroll_device, now)

        # The enrollment token is single-use.
        self.devices.save(revoked(enroll_device, now))

        user_id = enroll_device.user_id or self._owner_id(enroll_device.account_id)
        return self._register(enroll_device.account_id, device_name, user_id, now)

    def register_device_with_bootstrap(
        self, bootstrap_secret: str, device_name: str, *, now: datetime
    ) -> dict:
        """Register a new device using the bootstrap secret."""
        account = required(self.accounts.get_account(), AccountNotFoundError())
        if sha256_hash(bootstrap_secret) != account.bootstrap_secret_hash:
            raise InvalidBootstrapError()

        self.accounts.save(replace(account, bootstrap_used=True))
        return self._register(account.id, device_name, self._owner_id(account.id), now)
