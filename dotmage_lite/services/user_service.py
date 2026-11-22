"""Team users & invitations business logic (spec K, Phase 3)."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from functools import partial

from dotmage_lite.audit import AuditAction
from dotmage_lite.constructors import audit_event, new_device, new_invitation, new_user
from dotmage_lite.domain.access import acting_user, parse_ttl
from dotmage_lite.domain.query import required
from dotmage_lite.domain.team import (
    check_invitation,
    check_not_last_owner,
    devices_to_revoke,
    is_pending,
)
from dotmage_lite.domain.updates import redeeming, removed, revoked, used, with_role
from dotmage_lite.domain.views import invitation_to_dict, iso, user_to_dict
from dotmage_lite.exceptions import (
    AccountNotFoundError,
    NotAnOwnerError,
    RotationInProgressError,
    UserExistsError,
    UserNotFoundError,
)
from dotmage_lite.models import Account, Actor, Device, Invitation, User
from dotmage_lite.repositories import AccountRepository, AuditRepository, Repository
from dotmage_lite.services.common import issue_device
from dotmage_lite.tokens import TokenGenerator


class UserService:
    def __init__(
        self,
        accounts: AccountRepository,
        users: Repository[User],
        invitations: Repository[Invitation],
        devices: Repository[Device],
        audit: AuditRepository,
        tokens: TokenGenerator,
        token_ttl: timedelta,
    ) -> None:
        self.accounts = accounts
        self.users = users
        self.invitations = invitations
        self.devices = devices
        self.audit = audit
        self.tokens = tokens
        self.token_ttl = token_ttl

    def _account(self) -> Account:
        return required(self.accounts.get_account(), AccountNotFoundError())

    def _team(self, account_id: str) -> list[User]:
        return self.users.filter(account_id=account_id, order_by="created_at")

    def _member(self, account: Account, user_id: str) -> User:
        return required(self.users.find(id=user_id, account_id=account.id), UserNotFoundError())

    def _invitation(self, invitation_id: str, redeem_secret: str, now: datetime) -> Invitation:
        return check_invitation(self.invitations.get(invitation_id), redeem_secret, now)

    def list_users(self, actor: Actor, *, now: datetime) -> dict:
        account = self._account()
        invitations = self.invitations.filter(account_id=account.id, order_by="created_at")
        return {
            "users": [user_to_dict(u) for u in self._team(account.id)],
            "invitations": [invitation_to_dict(i, now) for i in invitations if is_pending(i)],
        }

    def invite(
        self, actor: Actor, *, name: str, role: str, ttl: str,
        redeem_hash: str, sealed_ak: str, now: datetime,
    ) -> dict:
        account = self._account()
        if account.rotation_new_gen is not None:
            # A sealed AK from mid-rotation could go stale before redemption.
            raise RotationInProgressError()

        inviter = acting_user(actor.user_id, self._team(account.id))
        if inviter is None or inviter.role != "owner":
            raise NotAnOwnerError()

        if self.users.find(account_id=account.id, name=name) is not None:
            raise UserExistsError(name)

        invitation = self.invitations.save(new_invitation(
            account, inviter, name=name, role=role, redeem_hash=redeem_hash,
            sealed_ak=sealed_ak, ttl=parse_ttl(ttl), now=now,
        ))

        self.audit.save(audit_event(
            AuditAction.USER_INVITED, replace(actor, user_id=inviter.id), now=now,
            meta={"name": name, "role": role},
        ))
        return {
            "invitation_id": invitation.id,
            "expires_at": iso(invitation.expires_at),
        }

    def redeem(self, invitation_id: str, redeem_secret: str, *, now: datetime) -> dict:
        """Step 1 (spec K.2): hand out the sealed AK."""
        invitation = self.invitations.save(
            redeeming(self._invitation(invitation_id, redeem_secret, now), now)
        )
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
        invitation = self._invitation(invitation_id, redeem_secret, now)
        account = self._account()

        if self.users.find(account_id=account.id, name=invitation.name) is not None:
            raise UserExistsError(invitation.name)

        user = self.users.save(new_user(
            account.id, invitation.name, invitation.role, key_gen=invitation.key_gen, now=now,
        ))
        device, raw_token, raw_refresh = issue_device(
            self.tokens, self.devices,
            partial(new_device, account.id, device_name,
                    expires_at=now + self.token_ttl, user_id=user.id, now=now),
        )
        self.invitations.save(used(invitation))

        self.audit.save(audit_event(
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
        target = self._member(account, user_id)
        check_not_last_owner(target, self._team(account.id), role)

        updated = self.users.save(with_role(target, role))

        self.audit.save(audit_event(
            AuditAction.USER_ROLE_CHANGED, actor, now=now,
            meta={"name": updated.name, "role": role},
        ))
        return {"id": updated.id, "name": updated.name, "role": updated.role}

    def remove_user(self, actor: Actor, user_id: str, *, now: datetime) -> dict:
        """Offboarding (spec K.5 / Phase 5): revoke devices.
        The caller is told to rotate the key — removal alone is not enough."""
        account = self._account()
        target = self._member(account, user_id)
        check_not_last_owner(target, self._team(account.id))

        self.users.save(removed(target, now))
        to_revoke = devices_to_revoke(self.devices.filter(account_id=account.id), target.id)
        for dev in to_revoke:
            self.devices.save(revoked(dev, now))

        self.audit.save(audit_event(
            AuditAction.USER_REMOVED, actor, now=now,
            meta={"name": target.name, "devices_revoked": len(to_revoke)},
        ))
        return {
            "id": target.id,
            "name": target.name,
            "devices_revoked": len(to_revoke),
            "rotation_required": True,
        }
