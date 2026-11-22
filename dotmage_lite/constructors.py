"""Constructors: every new entity is built here from explicit arguments.

Before, services assembled `Revision(...)`, `Device(...)`, `AuditLog(...)`
inline, each with its own copy of the rules (number of the next revision,
expiry = now + ttl, which user an audit event belongs to, hand-written JSON in
`meta`). Constructors are calculations: same arguments -> equal entity
(apart from the generated `id`), nothing is stored or mutated.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta

from dotmage_lite.domain.revisions import next_rev_number, stored_parent_rev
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


def new_account(bootstrap_secret_hash: str, *, now: datetime) -> Account:
    return Account(bootstrap_secret_hash=bootstrap_secret_hash, created_at=now)


def new_user(
    account_id: str, name: str, role: str, *, now: datetime, key_gen: int = 1
) -> User:
    return User(account_id=account_id, name=name, role=role, key_gen=key_gen, created_at=now)


def new_app(account_id: str, name: str, *, now: datetime) -> App:
    return App(account_id=account_id, name=name, created_at=now, updated_at=now)


def new_environment(app_id: str, name: str, *, now: datetime) -> Environment:
    return Environment(app_id=app_id, name=name, created_at=now, updated_at=now)


# -- revisions ------------------------------------------------------------- #


def pushed_revision(
    env: Environment, actor: Actor, *,
    blob: str, content_hash: str | None, parent_rev: int, key_gen: int, now: datetime,
) -> Revision:
    """A new revision on top of `env`; raises RevisionConflictError if `parent_rev` is stale."""
    return Revision(
        environment_id=env.id,
        rev_number=next_rev_number(env.latest_rev, parent_rev),
        blob=blob,
        content_hash=content_hash,
        parent_rev=stored_parent_rev(parent_rev),
        device_id=actor.device_id,
        key_gen=key_gen,
        created_at=now,
    )


def rollback_revision(
    env: Environment, source: Revision, actor: Actor, *, now: datetime
) -> Revision:
    """A copy of `source` placed on top of `env` (history is never rewritten)."""
    return Revision(
        environment_id=env.id,
        rev_number=env.latest_rev + 1,
        blob=source.blob,
        content_hash=source.content_hash,
        parent_rev=env.latest_rev,
        device_id=actor.device_id,
        rollback_of=source.rev_number,
        key_gen=source.key_gen,
        created_at=now,
    )


# -- devices --------------------------------------------------------------- #


def new_device(
    account_id: str, name: str, *,
    token_hash: str, refresh_hash: str | None, expires_at: datetime,
    user_id: str | None, now: datetime,
    allowed_app: str | None = None, allowed_env: str | None = None,
) -> Device:
    return Device(
        account_id=account_id,
        name=name,
        token_hash=token_hash,
        refresh_hash=refresh_hash,
        token_expires_at=expires_at,
        created_at=now,
        last_seen_at=now,
        user_id=user_id,
        allowed_app=allowed_app,
        allowed_env=allowed_env,
    )


def enrollment_device(
    actor: Actor, name: str, *, token_hash: str, ttl: timedelta, now: datetime
) -> Device:
    """A single-use enrollment token, stored as a not-yet-seen pseudo-device.

    It carries the caller's identity so the device enrolled with it belongs to
    the same user, not the owner.
    """
    return Device(
        account_id=actor.account_id,
        name=f"enroll:{name}",
        token_hash=token_hash,
        token_expires_at=now + ttl,
        created_at=now,
        user_id=actor.user_id,
    )


def ci_device(
    actor: Actor, app: str, env: str, *,
    token_hash: str, refresh_hash: str, ttl: timedelta, now: datetime,
) -> Device:
    """A device token restricted to one app/env."""
    return new_device(
        actor.account_id, f"ci:{app}/{env}",
        token_hash=token_hash, refresh_hash=refresh_hash, expires_at=now + ttl,
        user_id=actor.user_id, now=now, allowed_app=app, allowed_env=env,
    )


# -- team ------------------------------------------------------------------ #


def new_invitation(
    account: Account, inviter: User, *,
    name: str, role: str, redeem_hash: str, sealed_ak: str, ttl: timedelta, now: datetime,
) -> Invitation:
    return Invitation(
        account_id=account.id,
        name=name,
        role=role,
        redeem_hash=redeem_hash,
        sealed_ak=sealed_ak,
        key_gen=account.current_key_gen,
        status="pending",
        created_by=inviter.id,
        expires_at=now + ttl,
        created_at=now,
    )


# -- audit ----------------------------------------------------------------- #


def audit_event(
    action: str, actor: Actor, *, now: datetime,
    app_name: str | None = None, env_name: str | None = None,
    rev_number: int | None = None, meta: dict | None = None,
) -> AuditLog:
    return AuditLog(
        account_id=actor.account_id,
        device_id=actor.device_id,
        user_id=actor.user_id,
        action=action,
        app_name=app_name,
        env_name=env_name,
        rev_number=rev_number,
        meta=json.dumps(meta, ensure_ascii=False) if meta is not None else None,
        created_at=now,
    )
