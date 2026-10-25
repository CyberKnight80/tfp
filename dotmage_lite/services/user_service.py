"""Team users & invitations business logic (spec K, Phase 3)."""

from __future__ import annotations

from datetime import datetime, timedelta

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
from dotmage_lite.exceptions import (
    AccountNotFoundError,
    NotAnOwnerError,
    RotationInProgressError,
    UserExistsError,
    UserNotFoundError,
)
from dotmage_lite.models import Account, Actor, Device, Invitation, User
from dotmage_lite.repositories import (
    AccountRepository,
    AuditRepository,
    DeviceRepository,
    InvitationRepository,
    UserRepository,
)
from dotmage_lite.tokens import TokenGenerator


class UserService:
    def __init__(
        self,
        account_repo: AccountRepository,
        user_repo: UserRepository,
        invitation_repo: InvitationRepository,
        device_repo: DeviceRepository,
        audit_repo: AuditRepository,
        tokens: TokenGenerator,
        token_ttl: timedelta,
    ) -> None:
        self.account_repo = account_repo
        self.user_repo = user_repo
        self.invitation_repo = invitation_repo
        self.device_repo = device_repo
        self.audit_repo = audit_repo
        self.tokens = tokens
        self.token_ttl = token_ttl

    def _account(self) -> Account:
        account = self.account_repo.get_account()
        if account is None:
            raise AccountNotFoundError()
        return account

    def _acting_user(self, actor: Actor) -> User | None:
        user = self.user_repo.get_by_id(actor.user_id) if actor.user_id else None
        if user is None:
            user = owner_of(self.user_repo.list_by_account(actor.account_id))
        return user

    def list_users(self, actor: Actor, *, now: datetime) -> dict:
        account = self._account()
        users = self.user_repo.list_by_account(account.id)
        invitations = self.invitation_repo.list_pending(account.id)
        return {
            "users": [user_to_dict(u) for u in users],
            "invitations": [invitation_to_dict(i, now) for i in invitations],
        }

    def invite(
        self, actor: Actor, *, name: str, role: str, ttl: str,
        redeem_hash: str, sealed_ak: str, now: datetime,
    ) -> dict:
        account = self._account()
        if account.rotation_new_gen is not None:
            # A sealed AK from mid-rotation could go stale before redemption.
            raise RotationInProgressError()

        inviter = self._acting_user(actor)
        if inviter is None or inviter.role != "owner":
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
            created_by=inviter.id,
            expires_at=now + parse_ttl(ttl),
            created_at=now,
        )
        self.invitation_repo.create(invitation)

        self.audit_repo.log(
            AuditAction.USER_INVITED, account.id, actor.device_id,
            user_id=inviter.id, created_at=now,
            meta=f'{{"name": "{name}", "role": "{role}"}}',
        )
        return {
            "invitation_id": invitation.id,
            "expires_at": iso(invitation.expires_at),
        }

    def redeem(self, invitation_id: str, redeem_secret: str, *, now: datetime) -> dict:
        """Step 1 (spec K.2): hand out the sealed AK."""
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

    def complete(
        self, invitation_id: str, redeem_secret: str, device_name: str, *, now: datetime
    ) -> dict:
        """Step 2 (spec K.2): create the user + first device, burn the invite."""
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

        raw_token, token_hash = self.tokens.device()
        raw_refresh, refresh_hash = self.tokens.refresh()
        device = Device(
            account_id=account.id,
            name=device_name,
            token_hash=token_hash,
            refresh_hash=refresh_hash,
            token_expires_at=now + self.token_ttl,
            created_at=now,
            last_seen_at=now,
            user_id=user.id,
        )
        self.device_repo.create(device)

        invitation.status = "used"
        invitation.sealed_ak = None

        self.audit_repo.log(
            AuditAction.USER_JOINED, account.id, device.id,
            user_id=user.id, created_at=now,
            meta=f'{{"name": "{user.name}", "role": "{user.role}"}}',
        )

        return {
            "user_id": user.id,
            "device_id": device.id,
            "device_token": raw_token,
            "refresh_token": raw_refresh,
            "expires_at": iso(device.token_expires_at),
        }

    def change_role(self, actor: Actor, user_id: str, role: str, *, now: datetime) -> dict:
        account = self._account()
        target = self.user_repo.get_by_id(user_id)
        if target is None or target.account_id != account.id:
            raise UserNotFoundError()
        check_not_last_owner(target, self.user_repo.list_by_account(account.id), role)

        target.role = role

        self.audit_repo.log(
            AuditAction.USER_ROLE_CHANGED, account.id, actor.device_id,
            user_id=actor.user_id, created_at=now,
            meta=f'{{"name": "{target.name}", "role": "{role}"}}',
        )
        return {"id": target.id, "name": target.name, "role": target.role}

    def remove_user(self, actor: Actor, user_id: str, *, now: datetime) -> dict:
        """Offboarding (spec K.5 / Phase 5): revoke devices.
        The caller is told to rotate the key — removal alone is not enough."""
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
            AuditAction.USER_REMOVED, account.id, actor.device_id,
            user_id=actor.user_id, created_at=now,
            meta=f'{{"name": "{target.name}", "devices_revoked": {revoked}}}',
        )
        return {
            "id": target.id,
            "name": target.name,
            "devices_revoked": revoked,
            "rotation_required": True,
        }
