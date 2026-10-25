"""Calculations: pure functions extracted from the services, guards and client.

Every function here depends only on its arguments: no clock, no randomness, no
repositories, no mutation of what it is given. Raising a domain error is part
of the result (same input -> same error), not a side effect.
"""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Iterable, Sequence, TypeVar

from dotmage_lite import crypto
from dotmage_lite.exceptions import (
    BadRevisionError,
    DeviceRevokedError,
    DeviceScopeError,
    EnrollmentTokenExpiredError,
    EnrollmentTokenRevokedError,
    InvitationInvalidError,
    LastOwnerError,
    NotAnOwnerError,
    RevisionConflictError,
    RevisionNotFoundError,
    RoleForbiddenError,
    RotationConflictError,
    RotationIncompleteError,
    RotationInProgressError,
    RotationNotActiveError,
    TokenExpiredError,
)
from dotmage_lite.models import (
    Account,
    Actor,
    App,
    AuditLog,
    Device,
    Environment,
    Invitation,
    Revision,
    User,
)
from dotmage_lite.tokens import sha256_hash

REDEEM_GRACE = timedelta(minutes=15)

T = TypeVar("T")


def iso(dt: datetime | None) -> str | None:
    """UTC timestamp as `YYYY-MM-DDTHH:MM:SS[.ffffff]Z`.

    The original `dt.isoformat() + "Z"` produced `...+00:00Z` for timezone-aware
    datetimes (every freshly created object); fixed once here for all callers.
    """
    if dt is None:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt.isoformat() + "Z"


# -- generic helpers ------------------------------------------------------- #


def required(value: T | None, error: Exception) -> T:
    """`value`, or `error` if there is nothing: replaces a dozen
    `x = repo.get(...); if x is None: raise XNotFound()` blocks."""
    if value is None:
        raise error
    return value


def matches(entity: object, criteria: dict) -> bool:
    return all(getattr(entity, field) == value for field, value in criteria.items())


def find_where(items: Iterable[T], **criteria) -> T | None:
    return next((item for item in items if matches(item, criteria)), None)


def filter_where(items: Iterable[T], *, order_by: str | None = None, **criteria) -> list[T]:
    selected = [item for item in items if matches(item, criteria)]
    if order_by is not None:
        selected.sort(key=lambda item: getattr(item, order_by))
    return selected


# -- ttl ---------------------------------------------------------------------- #

_TTL_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400}


def parse_ttl(value: str) -> timedelta:
    """`"90"`, `"15m"`, `"2 h"`, `"7D"` -> timedelta.

    Replaces two different copies from the original: device_service returned
    seconds (regex, allowed a space, no upper case), user_service returned a
    timedelta (endswith, allowed upper case, no space). This one accepts both.
    """
    m = re.fullmatch(r"(\d+)\s*([smhd]?)", value.strip().lower())
    if not m:
        raise ValueError(f"bad ttl '{value}': expected a number with optional s/m/h/d")
    amount, unit = int(m.group(1)), m.group(2) or "s"
    return timedelta(seconds=amount * _TTL_UNITS[unit])


# -- revisions ------------------------------------------------------------- #


def writable_key_gen(account: Account | None) -> int:
    """Writes are refused while a key rotation is in progress (spec L.2).

    Returns the key generation new blobs must be stamped with.
    """
    if account is None:
        return 1
    if account.rotation_new_gen is not None:
        raise RotationInProgressError()
    return account.current_key_gen


def next_rev_number(latest_rev: int, parent_rev: int) -> int:
    """Optimistic concurrency: a push must be based on the latest revision."""
    if parent_rev != latest_rev:
        raise RevisionConflictError(latest_rev, parent_rev)
    return latest_rev + 1


def stored_parent_rev(parent_rev: int) -> int | None:
    return parent_rev if parent_rev > 0 else None


def resolve_rev_number(rev: str, latest_rev: int) -> int:
    """`"last"` or a number -> a concrete revision number."""
    if rev == "last":
        rev_number = latest_rev
    else:
        try:
            rev_number = int(rev)
        except ValueError:
            raise BadRevisionError(rev)
    if rev_number == 0:
        raise RevisionNotFoundError()
    return rev_number


# -- devices / auth -------------------------------------------------------- #


def check_device_usable(device: Device, now: datetime) -> None:
    if device.revoked_at is not None:
        raise DeviceRevokedError()
    if device.token_expires_at < now:
        raise TokenExpiredError()


def check_enrollment_token(enroll_device: Device, now: datetime) -> None:
    if enroll_device.revoked_at is not None:
        raise EnrollmentTokenRevokedError()
    if enroll_device.token_expires_at < now:
        raise EnrollmentTokenExpiredError()


def check_device_scope(device: Device, app_name: str, env_name: str | None = None) -> None:
    """Raise DeviceScopeError if device is scoped and doesn't match the request."""
    if device.allowed_app is not None and device.allowed_app != app_name:
        raise DeviceScopeError()
    if device.allowed_env is not None and env_name is not None and device.allowed_env != env_name:
        raise DeviceScopeError()


def actor_of(device: Device) -> Actor:
    return Actor(account_id=device.account_id, device_id=device.id, user_id=device.user_id)


def owner_of(users: Iterable[User]) -> User | None:
    """The first active owner (users ordered by creation)."""
    return next((u for u in users if u.role == "owner" and u.status == "active"), None)


def acting_user(user_id: str | None, users: Sequence[User]) -> User | None:
    """Whose behalf a device acts on: its user, or the owner for a legacy
    (pre-team) device. Was copied three times: auth.acting_user,
    UserService._acting_user and inline in RotationService.complete."""
    user = find_where(users, id=user_id) if user_id else None
    return user or owner_of(users)


def check_role(user: User | None, required_role: str) -> None:
    """`editor`: owners and editors may write, viewers are read-only.
    `owner`: owners only. A device without a user row is treated as owner."""
    if user is None:
        return
    if required_role == "editor" and user.role == "viewer":
        raise RoleForbiddenError()
    if required_role == "owner" and user.role != "owner":
        raise NotAnOwnerError()


# -- team ------------------------------------------------------------------ #


PENDING_STATUSES = ("pending", "redeeming")


def is_pending(invitation: Invitation) -> bool:
    return invitation.status in PENDING_STATUSES


def invitation_status(invitation: Invitation, now: datetime) -> str:
    return "expired" if invitation.expires_at < now else invitation.status


def check_invitation(invitation: Invitation | None, redeem_secret: str, now: datetime) -> Invitation:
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
    return any(
        u.role == "owner" and u.status == "active" and u.id != user_id for u in users
    )


def check_not_last_owner(target: User, users: Iterable[User], new_role: str | None = None) -> None:
    """An owner may not be demoted (new_role) or removed (None) if no other owner is left."""
    if target.role != "owner" or new_role == "owner":
        return
    if not other_active_owner_exists(users, target.id):
        raise LastOwnerError()


def devices_to_revoke(devices: Iterable[Device], user_id: str) -> list[Device]:
    return [d for d in devices if d.user_id == user_id and d.revoked_at is None]


# -- rotation -------------------------------------------------------------- #


def check_rotation_begin(account: Account, new_key_gen: int) -> bool:
    """Validate a rotate/begin request. True means an idempotent resume."""
    if account.rotation_new_gen is not None:
        if account.rotation_new_gen == new_key_gen:
            return True
        raise RotationConflictError(
            f"another rotation to gen {account.rotation_new_gen} is in progress"
        )
    if new_key_gen != account.current_key_gen + 1:
        raise RotationConflictError(f"new_key_gen must be {account.current_key_gen + 1}")
    return False


def check_rotation_blob(account: Account, key_gen: int) -> None:
    if account.rotation_new_gen is None:
        raise RotationNotActiveError()
    if key_gen != account.rotation_new_gen:
        raise RotationConflictError(f"key_gen must be {account.rotation_new_gen}")


def check_rotation_complete(account: Account, stale_count: int) -> int:
    """Returns the generation to cut over to."""
    if account.rotation_new_gen is None:
        raise RotationNotActiveError()
    if stale_count > 0:
        raise RotationIncompleteError(stale_count)
    return account.rotation_new_gen


# -- audit ----------------------------------------------------------------- #


def filter_events(
    events: Sequence[AuditLog],
    app_name: str | None = None,
    env_name: str | None = None,
    limit: int = 100,
) -> list[AuditLog]:
    """Newest first (events come in insertion order), optional app/env filters."""
    selected = [
        e for e in reversed(events)
        if (app_name is None or e.app_name == app_name)
        and (env_name is None or e.env_name == env_name)
    ]
    return selected[:limit]


# -- copy-on-write updates: old value in, new value out ---------------------- #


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


# -- presentation (entity -> response dict) -------------------------------- #


def env_to_dict(e: Environment) -> dict:
    return {
        "id": e.id,
        "name": e.name,
        "latest_rev": e.latest_rev,
        "protected": e.protected,
        "created_at": iso(e.created_at),
        "updated_at": iso(e.updated_at),
    }


def app_to_dict(a: App, envs: Iterable[Environment] | None = None) -> dict:
    result = {
        "id": a.id,
        "name": a.name,
        "created_at": iso(a.created_at),
        "updated_at": iso(a.updated_at),
    }
    if envs is not None:
        result["environments"] = [env_to_dict(e) for e in envs]
    return result


def revision_to_dict(r: Revision) -> dict:
    return {
        "rev_number": r.rev_number,
        "blob": r.blob,
        "content_hash": r.content_hash,
        "created_at": iso(r.created_at),
        "device_id": r.device_id,
        "parent_rev": r.parent_rev,
        "rollback_of": r.rollback_of,
        "key_gen": r.key_gen,
    }


def revision_meta_to_dict(r: Revision) -> dict:
    return {
        "rev_number": r.rev_number,
        "content_hash": r.content_hash,
        "created_at": iso(r.created_at),
        "device_id": r.device_id,
        "rollback_of": r.rollback_of,
    }


def device_to_dict(d: Device) -> dict:
    return {
        "id": d.id,
        "name": d.name,
        "last_seen": iso(d.last_seen_at),
        "expires_at": iso(d.token_expires_at),
        "revoked": d.revoked_at is not None,
        "created_at": iso(d.created_at),
        "allowed_app": d.allowed_app,
        "allowed_env": d.allowed_env,
    }


def credentials_to_dict(device: Device, raw_token: str, raw_refresh: str) -> dict:
    return {
        "device_token": raw_token,
        "refresh_token": raw_refresh,
        "device_id": device.id,
        "token_expires_at": iso(device.token_expires_at),
    }


def user_to_dict(u: User) -> dict:
    return {
        "id": u.id,
        "name": u.name,
        "role": u.role,
        "status": u.status,
        "key_gen": u.key_gen,
        "created_at": iso(u.created_at),
    }


def invitation_to_dict(i: Invitation, now: datetime) -> dict:
    return {
        "id": i.id,
        "name": i.name,
        "role": i.role,
        "status": invitation_status(i, now),
        "expires_at": iso(i.expires_at),
    }


def event_to_dict(e: AuditLog, user_names: dict[str, str]) -> dict:
    return {
        "id": e.id,
        "device_id": e.device_id,
        "user": user_names.get(e.user_id) if e.user_id else None,
        "action": e.action,
        "app_name": e.app_name,
        "env_name": e.env_name,
        "rev_number": e.rev_number,
        "at": iso(e.created_at),
    }


# -- client side ----------------------------------------------------------- #


def merge_env(current: dict[str, str], updates: dict[str, str]) -> dict[str, str]:
    """`set`: a new dict, `current` is left untouched."""
    return {**current, **updates}


def without_keys(current: dict[str, str], keys: Iterable[str]) -> dict[str, str]:
    """`unset`: a new dict, `current` is left untouched."""
    dropped = set(keys)
    return {k: v for k, v in current.items() if k not in dropped}


def compute_diff(
    app: str, env: str, rev_a: int, rev_b: int,
    data_a: dict[str, str], data_b: dict[str, str],
) -> dict:
    """Compute a per-key diff going from ``rev_a`` (``data_a``) to ``rev_b`` (``data_b``)."""
    changes = []
    for key in sorted(set(data_a) | set(data_b)):
        in_a, in_b = key in data_a, key in data_b
        if in_a and not in_b:
            changes.append({"key": key, "kind": "removed", "old": data_a[key], "new": None})
        elif in_b and not in_a:
            changes.append({"key": key, "kind": "added", "old": None, "new": data_b[key]})
        elif data_a[key] != data_b[key]:
            changes.append({"key": key, "kind": "changed", "old": data_a[key], "new": data_b[key]})
        else:
            changes.append({"key": key, "kind": "unchanged", "old": data_a[key], "new": data_b[key]})
    return {"app": app, "env": env, "rev_a": rev_a, "rev_b": rev_b, "changes": changes}


def compute_drift(
    app: str, env: str, local: dict[str, str], remote_hash: str | None, remote_rev: int,
) -> dict:
    """Classify a local env against the latest remote revision (hash comparison)."""
    local_hash = crypto.content_hash(local)
    if remote_rev == 0:
        state = "no_remote"
    elif remote_hash is not None and remote_hash == local_hash:
        state = "synced"
    else:
        state = "diverged"
    return {
        "app": app, "env": env, "state": state,
        "local_hash": local_hash, "remote_hash": remote_hash, "remote_rev": remote_rev,
    }
