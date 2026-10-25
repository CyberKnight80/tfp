"""Device enrollment / token business logic."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from dotmage_lite.audit import AuditAction
from dotmage_lite.calculations import check_enrollment_token, credentials_to_dict, owner_of
from dotmage_lite.db import InMemoryDB
from dotmage_lite.exceptions import (
    AccountNotFoundError,
    InvalidBootstrapError,
    InvalidEnrollmentTokenError,
)
from dotmage_lite.models import Device
from dotmage_lite.repositories import (
    AccountRepository,
    AuditRepository,
    DeviceRepository,
    UserRepository,
)
from dotmage_lite.settings import Settings, get_settings
from dotmage_lite.tokens import generate_device_token, generate_refresh_token, sha256_hash


class AuthService:
    def __init__(
        self,
        account_repo: AccountRepository,
        device_repo: DeviceRepository,
        audit_repo: AuditRepository,
        settings: Settings,
        user_repo: UserRepository,
    ) -> None:
        self.account_repo = account_repo
        self.device_repo = device_repo
        self.audit_repo = audit_repo
        self.settings = settings
        self.user_repo = user_repo

    def register_device(self, enrollment_token: str, device_name: str) -> dict:
        now = datetime.now(timezone.utc)
        token_hash = sha256_hash(enrollment_token)
        enroll_device = self.device_repo.get_by_token_hash(token_hash)
        if enroll_device is None:
            raise InvalidEnrollmentTokenError()
        check_enrollment_token(enroll_device, now)

        account_id = enroll_device.account_id

        # Revoke the enrollment token (single-use)
        enroll_device.revoked_at = now

        # Create the new device
        new_raw_token, new_token_hash = generate_device_token()
        new_raw_refresh, new_refresh_hash = generate_refresh_token()

        owner = owner_of(self.user_repo.list_by_account(account_id))
        issuer_user_id = enroll_device.user_id or (owner and owner.id)
        device = Device(
            account_id=account_id,
            name=device_name,
            token_hash=new_token_hash,
            refresh_hash=new_refresh_hash,
            token_expires_at=now + timedelta(seconds=self.settings.token_ttl_seconds),
            created_at=now,
            last_seen_at=now,
            user_id=issuer_user_id or None,
        )
        self.device_repo.create(device)

        self.audit_repo.log(
            AuditAction.DEVICE_REGISTERED, account_id, device.id,
            created_at=now,
        )

        return credentials_to_dict(device, new_raw_token, new_raw_refresh)

    def register_device_with_bootstrap(self, bootstrap_secret: str, device_name: str) -> dict:
        """Register a new device using the bootstrap secret."""
        now = datetime.now(timezone.utc)
        account = self.account_repo.get_account()
        if account is None:
            raise AccountNotFoundError()

        provided_hash = sha256_hash(bootstrap_secret)
        if provided_hash != account.bootstrap_secret_hash:
            raise InvalidBootstrapError()

        new_raw_token, new_token_hash = generate_device_token()
        new_raw_refresh, new_refresh_hash = generate_refresh_token()

        owner = owner_of(self.user_repo.list_by_account(account.id))
        device = Device(
            account_id=account.id,
            name=device_name,
            token_hash=new_token_hash,
            refresh_hash=new_refresh_hash,
            token_expires_at=now + timedelta(seconds=self.settings.token_ttl_seconds),
            created_at=now,
            last_seen_at=now,
            user_id=owner.id if owner else None,
        )
        self.device_repo.create(device)
        account.bootstrap_used = True

        self.audit_repo.log(
            AuditAction.DEVICE_REGISTERED, account.id, device.id, created_at=now,
        )

        return credentials_to_dict(device, new_raw_token, new_raw_refresh)


def get_auth_service(db: InMemoryDB) -> AuthService:
    return AuthService(
        AccountRepository(db), DeviceRepository(db), AuditRepository(db),
        get_settings(), UserRepository(db),
    )
