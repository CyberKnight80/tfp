"""Entity -> response dict, timestamps, event listing."""

from __future__ import annotations

from datetime import datetime, timezone
from functools import partial
from itertools import islice
from operator import attrgetter
from typing import Callable, Iterable, Mapping, Sequence

from dotmage_lite.domain.rotation import StaleRevision
from dotmage_lite.domain.team import invitation_status
from dotmage_lite.functional import index_by
from dotmage_lite.models import (
    App,
    AuditLog,
    Device,
    Environment,
    Invitation,
    Revision,
    User,
)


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


def audit_feed(
    events: Sequence[AuditLog],
    users: Iterable[User],
    *,
    app_name: str | None = None,
    env_name: str | None = None,
    limit: int = 100,
) -> list[dict]:
    """Newest first (events come in insertion order), optional app/env filters, authors by name."""
    authors = index_by(users, attrgetter("id"))
    newest_first = reversed(events)
    relevant = filter(_about(app_name, env_name), newest_first)
    page = islice(relevant, limit)
    return list(map(partial(event_to_dict, authors=authors), page))


def _about(app_name: str | None, env_name: str | None) -> Callable[[AuditLog], bool]:
    """Matches events of the app and the environment; None matches any."""
    return lambda event: app_name in (None, event.app_name) and env_name in (None, event.env_name)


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


def event_to_dict(e: AuditLog, authors: Mapping[str, User]) -> dict:
    author = authors.get(e.user_id)
    return {
        "id": e.id,
        "device_id": e.device_id,
        "user": author.name if author else None,
        "action": e.action,
        "app_name": e.app_name,
        "env_name": e.env_name,
        "rev_number": e.rev_number,
        "at": iso(e.created_at),
    }


def stale_to_dict(stale: StaleRevision) -> dict:
    return {
        "app": stale.app.name,
        "env": stale.env.name,
        "rev_number": stale.revision.rev_number,
        "key_gen": stale.revision.key_gen,
        "blob": stale.revision.blob,
    }
