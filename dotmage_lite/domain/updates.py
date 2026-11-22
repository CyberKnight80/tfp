"""Copy-on-write updates: old value in, new value out."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime

from dotmage_lite.domain.team import redeeming_expiry
from dotmage_lite.models import (
    Account,
    App,
    Device,
    Environment,
    Invitation,
    Revision,
    User,
)


def with_latest_rev(env: Environment, rev_number: int, now: datetime) -> Environment:
    return replace(env, latest_rev=rev_number, updated_at=now)


def touched(app: App, now: datetime) -> App:
    return replace(app, updated_at=now)


def seen(device: Device, now: datetime) -> Device:
    return replace(device, last_seen_at=now)


def revoked(device: Device, now: datetime) -> Device:
    return replace(device, revoked_at=now)


def redeeming(invitation: Invitation, now: datetime) -> Invitation:
    return replace(
        invitation, status="redeeming", expires_at=redeeming_expiry(invitation.expires_at, now)
    )


def used(invitation: Invitation) -> Invitation:
    """The invite is burnt: the sealed key is dropped together with it."""
    return replace(invitation, status="used", sealed_ak=None)


def with_role(user: User, role: str) -> User:
    return replace(user, role=role)


def removed(user: User, now: datetime) -> User:
    return replace(user, status="removed", removed_at=now)


def with_key_gen(user: User, key_gen: int) -> User:
    return replace(user, key_gen=key_gen)


def rotation_started(account: Account, new_key_gen: int) -> Account:
    return replace(account, rotation_new_gen=new_key_gen)


def rotation_completed(account: Account, new_key_gen: int) -> Account:
    return replace(account, current_key_gen=new_key_gen, rotation_new_gen=None)


def reencrypted(revision: Revision, blob: str, key_gen: int) -> Revision:
    return replace(revision, blob=blob, key_gen=key_gen)
