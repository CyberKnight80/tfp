"""Team users & invitations business logic (spec K, Phase 3)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from dotmage_lite.audit import AuditAction
from dotmage_lite.calculations import (
    check_invitation,
    check_not_last_owner,
    devices_to_revoke,
    invitation_to_dict,
    iso,
    owner_of,
    parse_ttl,
    redeeming_expiry,
    user_to_dict,
)
from dotmage_lite.db import InMemoryDB
from dotmage_lite.exceptions import (
    AccountNotFoundError,
    NotAnOwnerError,
    RotationInProgressError,
    UserExistsError,
    UserNotFoundError,
)
from dotmage_lite.models import Device, Invitation, User
from dotmage_lite.repositories import (
    AccountRepository,
    AuditRepository,
    DeviceRepository,
    InvitationRepository,
    UserRepository,
)
from dotmage_lite.settings import Settings, get_settings
from dotmage_lite.tokens import generate_device_token, generate_refresh_token


class UserService:
    def __init__(
        self,
        account_repo: AccountRepository,
        user_repo: UserRepository,
        invitation_repo: InvitationRepository,
        device_repo: DeviceRepository,
        audit_repo: AuditRepository,
        settings: Settings,
    ) -> None:
        self.account_repo = account_repo
        self.user_repo = user_repo
        self.invitation_repo = invitation_repo
        self.device_repo = device_repo
        self.audit_repo = audit_repo
        self.settings = settings

    def _account(self):
        account = self.account_repo.get_account()
        if account is None:
            raise AccountNotFoundError()
        return account

    def _acting_user(self, device: Device) -> User | None:
        user = self.user_repo.get_by_id(device.user_id) if device.user_id else None
        if user is None:
            user = owner_of(self.user_repo.list_by_account(device.account_id))
        return user

    def list_users(self, device: Device) -> dict:
        now = datetime.now(timezone.utc)
        account = self._account()
        users = self.user_repo.list_by_account(account.id)
        invitations = self.invitation_repo.list_pending(account.id)
        return {
            "users": [user_to_dict(u) for u in users],
            "invitations": [invitation_to_dict(i, now) for i in invitations],
        }

    def invite(
        self, device: Device, *, name: str, role: str, ttl: str,
        redeem_hash: str, sealed_ak: str,
    ) -> dict:
        now = datetime.now(timezone.utc)
        account = self._account()
        if account.rotation_new_gen is not None:
            # A sealed AK from mid-rotation could go stale before redemption.
            raise RotationInProgressError()

        actor = self._acting_user(device)
        if actor is None or actor.role != "owner":
            raise NotAnOwnerError()

        if self.user_repo.get_by_account_and_name(account.id, name):
            raise UserExistsError(name)

        invitation = Invitation(
            account_id=account.id,
            name=name,
            role=role,
            redeem_hash=redeem_hash,
            sealed_ak=sealed_ak,
            key_gen=account.current_key_gen,
            status="pending",
            created_by=actor.id,
            expires_at=now + parse_ttl(ttl),
            created_at=now,
        )
        self.invitation_repo.create(invitation)

        self.audit_repo.log(
            AuditAction.USER_INVITED, account.id, device.id,
            created_at=now, meta=f'{{"name": "{name}", "role": "{role}"}}',
            user_id=actor.id,
        )
        return {
            "invitation_id": invitation.id,
            "expires_at": iso(invitation.expires_at),
        }

    def redeem(self, invitation_id: str, redeem_secret: str) -> dict:
        """Step 1 (spec K.2): hand out the sealed AK."""
        now = datetime.now(timezone.utc)
        invitation = check_invitation(
            self.invitation_repo.get_by_id(invitation_id), redeem_secret, now
        )

        invitation.status = "redeeming"
        invitation.expires_at = redeeming_expiry(invitation.expires_at, now)
        return {
            "sealed_ak": invitation.sealed_ak,
            "key_gen": invitation.key_gen,
            "name": invitation.name,
            "role": invitation.role,
        }

    def complete(self, invitation_id: str, redeem_secret: str, device_name: str) -> dict:
        """Step 2 (spec K.2): create the user + first device, burn the invite."""
        now = datetime.now(timezone.utc)
        invitation = check_invitation(
            self.invitation_repo.get_by_id(invitation_id), redeem_secret, now
        )
        account = self._account()

        if self.user_repo.get_by_account_and_name(account.id, invitation.name):
            raise UserExistsError(invitation.name)

        user = User(
            account_id=account.id,
            name=invitation.name,
            role=invitation.role,
            key_gen=invitation.key_gen,
            created_at=now,
        )
        self.user_repo.create(user)

        raw_token, token_hash = generate_device_token()
        raw_refresh, refresh_hash = generate_refresh_token()
        device = Device(
            account_id=account.id,
            name=device_name,
            token_hash=token_hash,
            refresh_hash=refresh_hash,
            token_expires_at=now + timedelta(seconds=self.settings.token_ttl_seconds),
            created_at=now,
            last_seen_at=now,
            user_id=user.id,
        )
        self.device_repo.create(device)

        invitation.status = "used"
        invitation.sealed_ak = None

        self.audit_repo.log(
            AuditAction.USER_JOINED, account.id, device.id,
            created_at=now, meta=f'{{"name": "{user.name}", "role": "{user.role}"}}',
            user_id=user.id,
        )

        return {
            "user_id": user.id,
            "device_id": device.id,
            "device_token": raw_token,
            "refresh_token": raw_refresh,
            "expires_at": iso(device.token_expires_at),
        }

    def change_role(self, device: Device, user_id: str, role: str) -> dict:
        now = datetime.now(timezone.utc)
        account = self._account()
        target = self.user_repo.get_by_id(user_id)
        if target is None or target.account_id != account.id:
            raise UserNotFoundError()
        check_not_last_owner(target, self.user_repo.list_by_account(account.id), role)
        target.role = role
        self.audit_repo.log(
            AuditAction.USER_ROLE_CHANGED, account.id, device.id,
            created_at=now, meta=f'{{"name": "{target.name}", "role": "{role}"}}',
        )
        return {"id": target.id, "name": target.name, "role": target.role}

    def remove_user(self, device: Device, user_id: str) -> dict:
        """Offboarding (spec K.5 / Phase 5): revoke devices.
        The caller is told to rotate the key — removal alone is not enough."""
        now = datetime.now(timezone.utc)
        account = self._account()
        target = self.user_repo.get_by_id(user_id)
        if target is None or target.account_id != account.id:
            raise UserNotFoundError()
        check_not_last_owner(target, self.user_repo.list_by_account(account.id))

        target.status = "removed"
        target.removed_at = now

        to_revoke = devices_to_revoke(self.device_repo.list_by_account(account.id), target.id)
        for dev in to_revoke:
            dev.revoked_at = now
        revoked = len(to_revoke)

        self.audit_repo.log(
            AuditAction.USER_REMOVED, account.id, device.id,
            created_at=now, meta=f'{{"name": "{target.name}", "devices_revoked": {revoked}}}',
        )
        return {
            "id": target.id,
            "name": target.name,
            "devices_revoked": revoked,
            "rotation_required": True,
        }


def get_user_service(db: InMemoryDB) -> UserService:
    return UserService(
        AccountRepository(db), UserRepository(db), InvitationRepository(db),
        DeviceRepository(db), AuditRepository(db), get_settings(),
    )
