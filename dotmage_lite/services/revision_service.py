"""Revision business logic."""

from __future__ import annotations

from datetime import datetime

from dotmage_lite.audit import AuditAction
from dotmage_lite.constructors import audit_event, pushed_revision, rollback_revision
from dotmage_lite.domain.revisions import resolve_rev_number, writable_key_gen
from dotmage_lite.domain.updates import touched, with_latest_rev
from dotmage_lite.domain.views import iso, revision_meta_to_dict, revision_to_dict
from dotmage_lite.models import Actor, App, Environment, Revision
from dotmage_lite.repositories import (
    AccountRepository,
    AppRepository,
    AuditRepository,
    EnvironmentRepository,
    RevisionRepository,
)
from dotmage_lite.services.common import find_revision, resolve_env


class RevisionService:
    def __init__(
        self,
        accounts: AccountRepository,
        apps: AppRepository,
        envs: EnvironmentRepository,
        revisions: RevisionRepository,
        audit: AuditRepository,
    ) -> None:
        self.accounts = accounts
        self.apps = apps
        self.envs = envs
        self.revisions = revisions
        self.audit = audit

    def _append(
        self, app: App, env: Environment, rev: Revision, actor: Actor, action: str, now: datetime,
    ) -> Revision:
        """Shared tail of push and rollback: store the revision, move the
        environment head, touch the app, write the audit event."""
        self.revisions.save(rev)
        self.envs.save(with_latest_rev(env, rev.rev_number, now))
        self.apps.save(touched(app, now))
        self.audit.save(audit_event(
            action, actor, now=now,
            app_name=app.name, env_name=env.name, rev_number=rev.rev_number,
        ))
        return rev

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
        key_gen = writable_key_gen(self.accounts.get_account())
        app, env = resolve_env(self.apps, self.envs, actor.account_id, app_name, env_name)
        rev = pushed_revision(
            env, actor,
            blob=blob, content_hash=content_hash, parent_rev=parent_rev, key_gen=key_gen, now=now,
        )
        self._append(app, env, rev, actor, AuditAction.PUSH, now)
        return {
            "rev_number": rev.rev_number,
            "created_at": iso(now),
            "device_id": actor.device_id,
        }

    def get_revision(
        self, actor: Actor, app_name: str, env_name: str, rev: str, *, now: datetime
    ) -> dict:
        _app, env = resolve_env(self.apps, self.envs, actor.account_id, app_name, env_name)
        revision = find_revision(self.revisions, env, resolve_rev_number(rev, env.latest_rev))

        self.audit.save(audit_event(
            AuditAction.PULL, actor, now=now,
            app_name=app_name, env_name=env_name, rev_number=revision.rev_number,
        ))
        return revision_to_dict(revision)

    def list_revisions(self, actor: Actor, app_name: str, env_name: str) -> dict:
        _app, env = resolve_env(self.apps, self.envs, actor.account_id, app_name, env_name)
        newest_first = reversed(self.revisions.filter(environment_id=env.id, order_by="rev_number"))
        return {"revisions": [revision_meta_to_dict(r) for r in newest_first]}

    def rollback(
        self, actor: Actor, app_name: str, env_name: str, to_rev: int, *, now: datetime
    ) -> dict:
        writable_key_gen(self.accounts.get_account())
        app, env = resolve_env(self.apps, self.envs, actor.account_id, app_name, env_name)
        source = find_revision(self.revisions, env, to_rev)

        rev = rollback_revision(env, source, actor, now=now)
        self._append(app, env, rev, actor, AuditAction.ROLLBACK, now)
        return {
            "rev_number": rev.rev_number,
            "copied_from": to_rev,
        }
