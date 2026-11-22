"""Device management business logic."""

from __future__ import annotations

from datetime import datetime
from functools import partial

from dotmage_lite.audit import AuditAction
from dotmage_lite.constructors import audit_event, ci_device, enrollment_device
from dotmage_lite.domain.access import parse_ttl
from dotmage_lite.domain.query import required
from dotmage_lite.domain.updates import revoked
from dotmage_lite.domain.views import credentials_to_dict, device_to_dict, iso
from dotmage_lite.exceptions import DeviceNotFoundError
from dotmage_lite.models import Actor, Device
from dotmage_lite.repositories import AuditRepository, Repository
from dotmage_lite.services.common import issue_device
from dotmage_lite.tokens import TokenGenerator


class DeviceService:
    def __init__(
        self,
        devices: Repository[Device],
        audit: AuditRepository,
        tokens: TokenGenerator,
    ) -> None:
        self.devices = devices
        self.audit = audit
        self.tokens = tokens

    def list_devices(self, actor: Actor) -> dict:
        devices = self.devices.filter(account_id=actor.account_id, order_by="created_at")
        return {"devices": [device_to_dict(d) for d in devices]}

    def revoke_device(self, actor: Actor, target_device_id: str, *, now: datetime) -> dict:
        target = required(
            self.devices.find(id=target_device_id, account_id=actor.account_id),
            DeviceNotFoundError(),
        )
        self.devices.save(revoked(target, now))

        self.audit.save(audit_event(
            AuditAction.DEVICE_REVOKED, actor, now=now,
            meta={"revoked_device_id": target_device_id},
        ))
        return {"ok": True}

    def create_enroll_token(
        self, actor: Actor, name: str, ttl: str, kind: str, *, now: datetime
    ) -> dict:
        raw_token, token_hash = self.tokens.enrollment()
        enroll_device = self.devices.save(enrollment_device(
            actor, name, token_hash=token_hash, ttl=parse_ttl(ttl), now=now,
        ))

        self.audit.save(audit_event(
            AuditAction.ENROLL_TOKEN_ISSUED, actor, now=now,
            meta={"name": name, "kind": kind, "ttl": ttl},
        ))
        return {
            "token": raw_token,
            "expires_at": iso(enroll_device.token_expires_at),
        }

    def create_ci_token(
        self, actor: Actor, app: str, env: str, ttl: str, *, now: datetime
    ) -> dict:
        """Create a scoped CI device token restricted to a specific app+env."""
        device, raw_token, raw_refresh = issue_device(
            self.tokens, self.devices,
            partial(ci_device, actor, app, env, ttl=parse_ttl(ttl), now=now),
        )

        self.audit.save(audit_event(
            AuditAction.ENROLL_TOKEN_ISSUED, actor, now=now,
            meta={"name": device.name, "kind": "ci", "app": app, "env": env},
        ))
        return credentials_to_dict(device, raw_token, raw_refresh)
