"""Device management business logic."""

from __future__ import annotations

from datetime import datetime, timedelta

from dotmage_lite.audit import AuditAction
from dotmage_lite.calculations import (
    credentials_to_dict,
    device_to_dict,
    iso,
    parse_ttl_seconds,
)
from dotmage_lite.exceptions import DeviceNotFoundError
from dotmage_lite.models import Actor, Device
from dotmage_lite.repositories import AuditRepository, DeviceRepository
from dotmage_lite.tokens import TokenGenerator


class DeviceService:
    def __init__(
        self,
        device_repo: DeviceRepository,
        audit_repo: AuditRepository,
        tokens: TokenGenerator,
    ) -> None:
        self.device_repo = device_repo
        self.audit_repo = audit_repo
        self.tokens = tokens

    def list_devices(self, actor: Actor) -> dict:
        devices = self.device_repo.list_by_account(actor.account_id)
        return {"devices": [device_to_dict(d) for d in devices]}

    def revoke_device(self, actor: Actor, target_device_id: str, *, now: datetime) -> dict:
        target = self.device_repo.get_by_id_and_account(target_device_id, actor.account_id)
        if target is None:
            raise DeviceNotFoundError()

        target.revoked_at = now

        self.audit_repo.log(
            AuditAction.DEVICE_REVOKED, actor.account_id, actor.device_id,
            user_id=actor.user_id, created_at=now,
            meta=f'{{"revoked_device_id": "{target_device_id}"}}',
        )
        return {"ok": True}

    def create_enroll_token(
        self, actor: Actor, name: str, ttl: str, kind: str, *, now: datetime
    ) -> dict:
        ttl_secs = parse_ttl_seconds(ttl)
        raw_token, token_hash = self.tokens.enrollment()

        enroll_device = Device(
            account_id=actor.account_id,
            name=f"enroll:{name}",
            token_hash=token_hash,
            token_expires_at=now + timedelta(seconds=ttl_secs),
            created_at=now,
            # Carry the caller's identity so the device enrolled with this token
            # belongs to the same user, not the owner.
            user_id=actor.user_id,
        )
        self.device_repo.create(enroll_device)

        self.audit_repo.log(
            AuditAction.ENROLL_TOKEN_ISSUED, actor.account_id, actor.device_id,
            user_id=actor.user_id, created_at=now,
            meta=f'{{"name": "{name}", "kind": "{kind}", "ttl": "{ttl}"}}',
        )

        return {
            "token": raw_token,
            "expires_at": iso(enroll_device.token_expires_at),
        }

    def create_ci_token(
        self, actor: Actor, app: str, env: str, ttl: str, *, now: datetime
    ) -> dict:
        """Create a scoped CI device token restricted to a specific app+env."""
        ttl_secs = parse_ttl_seconds(ttl)
        raw_token, token_hash = self.tokens.device()
        raw_refresh, refresh_hash = self.tokens.refresh()

        ci_device = Device(
            account_id=actor.account_id,
            name=f"ci:{app}/{env}",
            token_hash=token_hash,
            refresh_hash=refresh_hash,
            token_expires_at=now + timedelta(seconds=ttl_secs),
            created_at=now,
            last_seen_at=now,
            user_id=actor.user_id,
            allowed_app=app,
            allowed_env=env,
        )
        self.device_repo.create(ci_device)

        self.audit_repo.log(
            AuditAction.ENROLL_TOKEN_ISSUED, actor.account_id, actor.device_id,
            user_id=actor.user_id, created_at=now,
            meta=f'{{"name": "ci:{app}/{env}", "kind": "ci", "app": "{app}", "env": "{env}"}}',
        )

        return credentials_to_dict(ci_device, raw_token, raw_refresh)
