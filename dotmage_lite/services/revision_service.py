"""Revision business logic."""

from __future__ import annotations

from datetime import datetime

from dotmage_lite.audit import AuditAction
from dotmage_lite.calculations import (
    iso,
    resolve_rev_number,
    revision_meta_to_dict,
    revision_to_dict,
    touched,
    with_latest_rev,
    writable_key_gen,
)
from dotmage_lite.constructors import audit_event, pushed_revision, rollback_revision
from dotmage_lite.exceptions import AppOrEnvNotFoundError, RevisionNotFoundError
from dotmage_lite.models import Account, Actor, App, Environment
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

        rev = pushed_revision(
            environment, actor,
            blob=blob, content_hash=content_hash, parent_rev=parent_rev,
            key_gen=current_gen, now=now,
        )
        self.revision_repo.create(rev)
        self.env_repo.save(with_latest_rev(environment, rev.rev_number, now))
        self.app_repo.save(touched(app, now))

        self.audit_repo.add(audit_event(
            AuditAction.PUSH, actor, now=now,
            app_name=app_name, env_name=env_name, rev_number=rev.rev_number,
        ))

        return {
            "rev_number": rev.rev_number,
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

        self.audit_repo.add(audit_event(
            AuditAction.PULL, actor, now=now,
            app_name=app_name, env_name=env_name, rev_number=rev_number,
        ))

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

        rev = rollback_revision(environment, source, actor, now=now)
        self.revision_repo.create(rev)
        self.env_repo.save(with_latest_rev(environment, rev.rev_number, now))
        self.app_repo.save(touched(app, now))

        self.audit_repo.add(audit_event(
            AuditAction.ROLLBACK, actor, now=now,
            app_name=app_name, env_name=env_name, rev_number=rev.rev_number,
        ))

        return {
            "rev_number": rev.rev_number,
            "copied_from": to_rev,
        }
