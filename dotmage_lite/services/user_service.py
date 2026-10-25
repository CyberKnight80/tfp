"""Team users & invitations business logic (spec K, Phase 3)."""

from __future__ import annotations

from dataclasses import replace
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
    redeeming,
    removed,
    revoked,
    used,
    user_to_dict,
    with_role,
)
from dotmage_lite.constructors import audit_event, new_device, new_invitation, new_user
from dotmage_lite.exceptions import (
    AccountNotFoundError,
    NotAnOwnerError,
    RotationInProgressError,
    UserExistsError,
    UserNotFoundError,
)
from dotmage_lite.models import Account, Actor, User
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

        invitation = new_invitation(
            account, inviter, name=name, role=role, redeem_hash=redeem_hash,
            sealed_ak=sealed_ak, ttl=parse_ttl(ttl), now=now,
        )
        self.invitation_repo.create(invitation)

        self.audit_repo.add(audit_event(
            AuditAction.USER_INVITED, replace(actor, user_id=inviter.id), now=now,
            meta={"name": name, "role": role},
        ))
        return {
            "invitation_id": invitation.id,
            "expires_at": iso(invitation.expires_at),
        }

    def redeem(self, invitation_id: str, redeem_secret: str, *, now: datetime) -> dict:
        """Step 1 (spec K.2): hand out the sealed AK."""
        invitation = check_invitation(
            self.invitation_repo.get_by_id(invitation_id), redeem_secret, now
        )

        invitation = self.invitation_repo.save(redeeming(invitation, now))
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

        user = new_user(
            account.id, invitation.name, invitation.role, key_gen=invitation.key_gen, now=now,
        )
        self.user_repo.create(user)

        raw_token, token_hash = self.tokens.device()
        raw_refresh, refresh_hash = self.tokens.refresh()
        device = new_device(
            account.id, device_name, token_hash=token_hash, refresh_hash=refresh_hash,
            expires_at=now + self.token_ttl, user_id=user.id, now=now,
        )
        self.device_repo.create(device)

        self.invitation_repo.save(used(invitation))

        self.audit_repo.add(audit_event(
            AuditAction.USER_JOINED, Actor(account.id, device.id, user.id), now=now,
            meta={"name": user.name, "role": user.role},
        ))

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

        updated = self.user_repo.save(with_role(target, role))

        self.audit_repo.add(audit_event(
            AuditAction.USER_ROLE_CHANGED, actor, now=now,
            meta={"name": updated.name, "role": role},
        ))
        return {"id": updated.id, "name": updated.name, "role": updated.role}

    def remove_user(self, actor: Actor, user_id: str, *, now: datetime) -> dict:
        """Offboarding (spec K.5 / Phase 5): revoke devices.
        The caller is told to rotate the key — removal alone is not enough."""
        account = self._account()
        target = self.user_repo.get_by_id(user_id)
        if target is None or target.account_id != account.id:
            raise UserNotFoundError()
        check_not_last_owner(target, self.user_repo.list_by_account(account.id))

        self.user_repo.save(removed(target, now))

        to_revoke = devices_to_revoke(self.device_repo.list_by_account(account.id), target.id)
        for dev in to_revoke:
            self.device_repo.save(revoked(dev, now))

        self.audit_repo.add(audit_event(
            AuditAction.USER_REMOVED, actor, now=now,
            meta={"name": target.name, "devices_revoked": len(to_revoke)},
        ))
        return {
            "id": target.id,
            "name": target.name,
            "devices_revoked": len(to_revoke),
            "rotation_required": True,
        }
