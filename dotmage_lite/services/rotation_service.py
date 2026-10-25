"""Account-key rotation business logic (spec L)."""

from __future__ import annotations

from datetime import datetime, timezone

from dotmage_lite.audit import AuditAction
from dotmage_lite.calculations import (
    check_rotation_begin,
    check_rotation_blob,
    check_rotation_complete,
    owner_of,
)
from dotmage_lite.db import InMemoryDB
from dotmage_lite.exceptions import (
    AccountNotFoundError,
    AppOrEnvNotFoundError,
    RevisionNotFoundError,
)
from dotmage_lite.models import Device
from dotmage_lite.repositories import (
    AccountRepository,
    AppRepository,
    AuditRepository,
    EnvironmentRepository,
    RevisionRepository,
    UserRepository,
)

STALE_PAGE_LIMIT = 500


class RotationService:
    def __init__(
        self,
        account_repo: AccountRepository,
        app_repo: AppRepository,
        env_repo: EnvironmentRepository,
        revision_repo: RevisionRepository,
        audit_repo: AuditRepository,
        user_repo: UserRepository,
    ) -> None:
        self.account_repo = account_repo
        self.app_repo = app_repo
        self.env_repo = env_repo
        self.revision_repo = revision_repo
        self.audit_repo = audit_repo
        self.user_repo = user_repo

    def _account(self):
        account = self.account_repo.get_account()
        if account is None:
            raise AccountNotFoundError()
        return account

    def _stale_count(self, account_id: str, new_gen: int) -> int:
        return len(self.revision_repo.list_stale(account_id, new_gen))

    def begin(self, device: Device, new_key_gen: int) -> dict:
        now = datetime.now(timezone.utc)
        account = self._account()
        if check_rotation_begin(account, new_key_gen):
            # Idempotent re-begin with the same target generation (resume).
            return {
                "new_key_gen": new_key_gen,
                "stale_count": self._stale_count(account.id, new_key_gen),
            }

        account.rotation_new_gen = new_key_gen
        stale = self._stale_count(account.id, new_key_gen)
        self.audit_repo.log(
            AuditAction.ROTATE_BEGIN, account.id, device.id,
            created_at=now, meta=f'{{"new_gen": {new_key_gen}, "stale": {stale}}}',
        )
        return {"new_key_gen": new_key_gen, "stale_count": stale}

    def status(self, device: Device) -> dict:
        account = self._account()
        if account.rotation_new_gen is None:
            return {
                "in_progress": False,
                "current_key_gen": account.current_key_gen,
            }
        new_gen = account.rotation_new_gen
        rows = self.revision_repo.list_stale(account.id, new_gen)[:STALE_PAGE_LIMIT]
        return {
            "in_progress": True,
            "current_key_gen": account.current_key_gen,
            "new_key_gen": new_gen,
            "stale_count": self._stale_count(account.id, new_gen),
            "stale": [
                {"app": app_name, "env": env_name, "rev_number": rev.rev_number,
                 "key_gen": rev.key_gen, "blob": rev.blob}
                for rev, env_name, app_name in rows
            ],
        }

    def put_blob(
        self, device: Device, app_name: str, env_name: str, rev: int,
        *, blob: str, key_gen: int,
    ) -> dict:
        now = datetime.now(timezone.utc)
        account = self._account()
        check_rotation_blob(account, key_gen)

        app = self.app_repo.get_by_account_and_name(account.id, app_name)
        if app is None:
            raise AppOrEnvNotFoundError()
        env = self.env_repo.get_by_app_and_name(app.id, env_name)
        if env is None:
            raise AppOrEnvNotFoundError()
        revision = self.revision_repo.get_by_env_and_number(env.id, rev)
        if revision is None:
            raise RevisionNotFoundError(rev)

        revision.blob = blob
        revision.key_gen = key_gen

        self.audit_repo.log(
            AuditAction.ROTATE_BLOB, account.id, device.id,
            app_name=app_name, env_name=env_name, rev_number=rev, created_at=now,
        )
        return {"rev_number": rev, "key_gen": key_gen}

    def complete(self, device: Device) -> dict:
        now = datetime.now(timezone.utc)
        account = self._account()
        new_gen = check_rotation_complete(
            account,
            self._stale_count(account.id, account.rotation_new_gen or 0),
        )

        # Cut over: the new generation becomes the account's live one.
        account.current_key_gen = new_gen

        # The rotator's user row cuts over with the account (spec K.0/L.1).
        user = self.user_repo.get_by_id(device.user_id) if device.user_id else None
        if user is None:
            user = owner_of(self.user_repo.list_by_account(account.id))
        if user is not None:
            user.key_gen = new_gen

        account.rotation_new_gen = None

        self.audit_repo.log(
            AuditAction.ROTATE_COMPLETE, account.id, device.id,
            created_at=now, meta=f'{{"new_gen": {new_gen}}}',
        )
        return {"current_key_gen": new_gen}


def get_rotation_service(db: InMemoryDB) -> RotationService:
    return RotationService(
        AccountRepository(db), AppRepository(db), EnvironmentRepository(db),
        RevisionRepository(db), AuditRepository(db), UserRepository(db),
    )
