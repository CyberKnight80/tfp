"""Rules of account key rotation."""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial
from operator import attrgetter
from typing import Iterable, Mapping

from dotmage_lite.exceptions import (
    RotationConflictError,
    RotationIncompleteError,
    RotationNotActiveError,
)
from dotmage_lite.functional import index_by
from dotmage_lite.models import Account, App, Environment, Revision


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


@dataclass(frozen=True)
class StaleRevision:
    """A revision still encrypted with an old key, with the app and environment it lives in."""

    app: App
    env: Environment
    revision: Revision


def stale_revisions(
    revisions: Iterable[Revision],
    envs: Iterable[Environment],
    apps: Iterable[App],
    account_id: str,
    new_gen: int,
) -> list[StaleRevision]:
    """Revisions of the account encrypted before `new_gen`, by app, environment and number."""
    envs_by_id = index_by(envs, attrgetter("id"))
    apps_by_id = index_by(apps, attrgetter("id"))
    outdated = filter(lambda revision: revision.key_gen < new_gen, revisions)
    placed = map(partial(_place, envs_by_id, apps_by_id), outdated)
    owned = filter(lambda stale: stale.app.account_id == account_id, placed)
    return sorted(owned, key=attrgetter("app.name", "env.name", "revision.rev_number"))


def _place(
    envs: Mapping[str, Environment], apps: Mapping[str, App], revision: Revision
) -> StaleRevision:
    env = envs[revision.environment_id]
    return StaleRevision(apps[env.app_id], env, revision)
