"""Account-key rotation business logic (spec L)."""

from __future__ import annotations

from datetime import datetime
from itertools import islice

from dotmage_lite.audit import AuditAction
from dotmage_lite.constructors import audit_event
from dotmage_lite.domain.access import acting_user
from dotmage_lite.domain.query import required
from dotmage_lite.domain.rotation import (
    StaleRevision,
    check_rotation_begin,
    check_rotation_blob,
    check_rotation_complete,
    stale_revisions,
)
from dotmage_lite.domain.updates import (
    reencrypted,
    rotation_completed,
    rotation_started,
    with_key_gen,
)
from dotmage_lite.domain.views import stale_to_dict
from dotmage_lite.exceptions import AccountNotFoundError
from dotmage_lite.models import Account, Actor, User
from dotmage_lite.repositories import (
    AccountRepository,
    AppRepository,
    AuditRepository,
    EnvironmentRepository,
    Repository,
    RevisionRepository,
)
from dotmage_lite.services.common import find_revision, resolve_env

STALE_PAGE_LIMIT = 500


class RotationService:
    def __init__(
        self,
        accounts: AccountRepository,
        apps: AppRepository,
        envs: EnvironmentRepository,
        revisions: RevisionRepository,
        users: Repository[User],
        audit: AuditRepository,
    ) -> None:
        self.accounts = accounts
        self.apps = apps
        self.envs = envs
        self.revisions = revisions
        self.users = users
        self.audit = audit

    def _account(self) -> Account:
        return required(self.accounts.get_account(), AccountNotFoundError())

    def _stale(self, account_id: str, new_gen: int) -> list[StaleRevision]:
        return stale_revisions(
            self.revisions.filter(), self.envs.filter(), self.apps.filter(), account_id, new_gen
        )

    def _stale_count(self, account_id: str, new_gen: int) -> int:
        return len(self._stale(account_id, new_gen))

    def begin(self, actor: Actor, new_key_gen: int, *, now: datetime) -> dict:
        account = self._account()
        if check_rotation_begin(account, new_key_gen):
            # Idempotent re-begin with the same target generation (resume).
            return {
                "new_key_gen": new_key_gen,
                "stale_count": self._stale_count(account.id, new_key_gen),
            }

        self.accounts.save(rotation_started(account, new_key_gen))
        stale = self._stale_count(account.id, new_key_gen)

        self.audit.save(audit_event(
            AuditAction.ROTATE_BEGIN, actor, now=now,
            meta={"new_gen": new_key_gen, "stale": stale},
        ))
        return {"new_key_gen": new_key_gen, "stale_count": stale}

    def status(self, actor: Actor) -> dict:
        account = self._account()
        if account.rotation_new_gen is None:
            return {
                "in_progress": False,
                "current_key_gen": account.current_key_gen,
            }
        new_gen = account.rotation_new_gen
        stale = self._stale(account.id, new_gen)
        return {
            "in_progress": True,
            "current_key_gen": account.current_key_gen,
            "new_key_gen": new_gen,
            "stale_count": len(stale),
            "stale": list(map(stale_to_dict, islice(stale, STALE_PAGE_LIMIT))),
        }

    def put_blob(
        self, actor: Actor, app_name: str, env_name: str, rev: int,
        *, blob: str, key_gen: int, now: datetime,
    ) -> dict:
        account = self._account()
        check_rotation_blob(account, key_gen)

        _app, env = resolve_env(self.apps, self.envs, account.id, app_name, env_name)
        revision = find_revision(self.revisions, env, rev)
        self.revisions.save(reencrypted(revision, blob, key_gen))

        self.audit.save(audit_event(
            AuditAction.ROTATE_BLOB, actor, now=now,
            app_name=app_name, env_name=env_name, rev_number=rev,
        ))
        return {"rev_number": rev, "key_gen": key_gen}

    def complete(self, actor: Actor, *, now: datetime) -> dict:
        account = self._account()
        new_gen = check_rotation_complete(
            account,
            self._stale_count(account.id, account.rotation_new_gen or 0),
        )

        # Cut over: the new generation becomes the account's live one, and
        # the rotator's user row cuts over with it (spec K.0/L.1).
        self.accounts.save(rotation_completed(account, new_gen))
        team = self.users.filter(account_id=account.id, order_by="created_at")
        user = acting_user(actor.user_id, team)
        if user is not None:
            self.users.save(with_key_gen(user, new_gen))

        self.audit.save(audit_event(
            AuditAction.ROTATE_COMPLETE, actor, now=now, meta={"new_gen": new_gen},
        ))
        return {"current_key_gen": new_gen}
