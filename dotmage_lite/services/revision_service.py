"""Revision business logic."""

from __future__ import annotations

from datetime import datetime

from dotmage_lite.audit import AuditAction
from dotmage_lite.calculations import (
    iso,
    next_rev_number,
    resolve_rev_number,
    revision_meta_to_dict,
    revision_to_dict,
    stored_parent_rev,
    writable_key_gen,
)
from dotmage_lite.exceptions import AppOrEnvNotFoundError, RevisionNotFoundError
from dotmage_lite.models import Account, Actor, App, Environment, Revision
from dotmage_lite.repositories import (
    AccountRepository,
    AppRepository,
    AuditRepository,
    EnvironmentRepository,
    RevisionRepository,
)


class RevisionService:
    def __init__(
        self,
        app_repo: AppRepository,
        env_repo: EnvironmentRepository,
        revision_repo: RevisionRepository,
        audit_repo: AuditRepository,
        account_repo: AccountRepository,
    ) -> None:
        self.app_repo = app_repo
        self.env_repo = env_repo
        self.revision_repo = revision_repo
        self.audit_repo = audit_repo
        self.account_repo = account_repo

    def _account(self) -> Account | None:
        return self.account_repo.get_account()

    def _resolve_env(
        self, account_id: str, app_name: str, env_name: str
    ) -> tuple[App, Environment]:
        app = self.app_repo.get_by_account_and_name(account_id, app_name)
        if app is None:
            raise AppOrEnvNotFoundError()
        env = self.env_repo.get_by_app_and_name(app.id, env_name)
        if env is None:
            raise AppOrEnvNotFoundError()
        return app, env

    def push(
        self,
        actor: Actor,
        app_name: str,
        env_name: str,
        *,
        blob: str,
        content_hash: str | None,
        parent_rev: int,
        now: datetime,
    ) -> dict:
        current_gen = writable_key_gen(self._account())
        app = self.app_repo.get_by_account_and_name(actor.account_id, app_name)
        if app is None:
            raise AppOrEnvNotFoundError()
        environment = self.env_repo.get_by_app_and_name(app.id, env_name)
        if environment is None:
            raise AppOrEnvNotFoundError()

        new_rev_number = next_rev_number(environment.latest_rev, parent_rev)

        rev = Revision(
            environment_id=environment.id,
            rev_number=new_rev_number,
            blob=blob,
            content_hash=content_hash,
            parent_rev=stored_parent_rev(parent_rev),
            device_id=actor.device_id,
            created_at=now,
            key_gen=current_gen,
        )
        self.revision_repo.create(rev)

        environment.latest_rev = new_rev_number
        environment.updated_at = now
        app.updated_at = now

        self.audit_repo.log(
            AuditAction.PUSH, actor.account_id, actor.device_id,
            user_id=actor.user_id, created_at=now,
            app_name=app_name, env_name=env_name, rev_number=new_rev_number,
        )

        return {
            "rev_number": new_rev_number,
            "created_at": iso(now),
            "device_id": actor.device_id,
        }

    def get_revision(
        self, actor: Actor, app_name: str, env_name: str, rev: str, *, now: datetime
    ) -> dict:
        _app, environment = self._resolve_env(actor.account_id, app_name, env_name)

        rev_number = resolve_rev_number(rev, environment.latest_rev)
        revision = self.revision_repo.get_by_env_and_number(environment.id, rev_number)
        if revision is None:
            raise RevisionNotFoundError(rev_number)

        self.audit_repo.log(
            AuditAction.PULL, actor.account_id, actor.device_id,
            user_id=actor.user_id, created_at=now,
            app_name=app_name, env_name=env_name, rev_number=rev_number,
        )

        return revision_to_dict(revision)

    def list_revisions(self, actor: Actor, app_name: str, env_name: str) -> dict:
        _app, environment = self._resolve_env(actor.account_id, app_name, env_name)
        revisions = self.revision_repo.list_by_env(environment.id)
        return {"revisions": [revision_meta_to_dict(r) for r in revisions]}

    def rollback(
        self, actor: Actor, app_name: str, env_name: str, to_rev: int, *, now: datetime
    ) -> dict:
        writable_key_gen(self._account())
        app, environment = self._resolve_env(actor.account_id, app_name, env_name)

        source = self.revision_repo.get_by_env_and_number(environment.id, to_rev)
        if source is None:
            raise RevisionNotFoundError(to_rev)

        new_rev_number = environment.latest_rev + 1

        rev = Revision(
            environment_id=environment.id,
            rev_number=new_rev_number,
            blob=source.blob,
            content_hash=source.content_hash,
            parent_rev=environment.latest_rev,
            device_id=actor.device_id,
            rollback_of=to_rev,
            created_at=now,
            key_gen=source.key_gen,
        )
        self.revision_repo.create(rev)

        environment.latest_rev = new_rev_number
        environment.updated_at = now
        app.updated_at = now

        self.audit_repo.log(
            AuditAction.ROLLBACK, actor.account_id, actor.device_id,
            user_id=actor.user_id, created_at=now,
            app_name=app_name, env_name=env_name, rev_number=new_rev_number,
        )

        return {
            "rev_number": new_rev_number,
            "copied_from": to_rev,
        }
