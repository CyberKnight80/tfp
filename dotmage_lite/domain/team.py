"""Rules of the team: roles, invitations, the last owner."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Iterable

from dotmage_lite.domain.access import is_active_owner
from dotmage_lite.exceptions import InvitationInvalidError, LastOwnerError
from dotmage_lite.models import Device, Invitation, User
from dotmage_lite.tokens import sha256_hash

REDEEM_GRACE = timedelta(minutes=15)


PENDING_STATUSES = ("pending", "redeeming")


def is_pending(invitation: Invitation) -> bool:
    return invitation.status in PENDING_STATUSES


def invitation_status(invitation: Invitation, now: datetime) -> str:
    return "expired" if invitation.expires_at < now else invitation.status


def check_invitation(
    invitation: Invitation | None, redeem_secret: str, now: datetime
) -> Invitation:
    if invitation is None:
        raise InvitationInvalidError()
    if not is_pending(invitation):
        raise InvitationInvalidError()
    if invitation.expires_at < now:
        raise InvitationInvalidError()
    if sha256_hash(redeem_secret) != invitation.redeem_hash:
        raise InvitationInvalidError()
    return invitation


def redeeming_expiry(expires_at: datetime, now: datetime) -> datetime:
    """Redeeming state expires quickly so an abandoned step 2 self-heals."""
    return min(expires_at, now + REDEEM_GRACE)


def other_active_owner_exists(users: Iterable[User], user_id: str) -> bool:
    return any(is_active_owner(u) and u.id != user_id for u in users)


def check_not_last_owner(target: User, users: Iterable[User], new_role: str | None = None) -> None:
    """An owner may not be demoted (new_role) or removed (None) if no other owner is left."""
    if target.role != "owner" or new_role == "owner":
        return
    if not other_active_owner_exists(users, target.id):
        raise LastOwnerError()


def devices_to_revoke(devices: Iterable[Device], user_id: str) -> list[Device]:
    return [d for d in devices if d.user_id == user_id and d.revoked_at is None]
