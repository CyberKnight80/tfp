"""App & environment business logic."""

from __future__ import annotations

from datetime import datetime, timezone

from dotmage_lite.audit import AuditAction
from dotmage_lite.calculations import app_to_dict, env_to_dict
from dotmage_lite.db import InMemoryDB
from dotmage_lite.exceptions import (
    AppExistsError,
    AppNotFoundError,
    EnvExistsError,
    EnvNotFoundError,
)
from dotmage_lite.models import App, Device, Environment
from dotmage_lite.repositories import (
    AppRepository,
    AuditRepository,
    EnvironmentRepository,
    RevisionRepository,
)


class AppService:
    def __init__(
        self,
        app_repo: AppRepository,
        env_repo: EnvironmentRepository,
        revision_repo: RevisionRepository,
        audit_repo: AuditRepository,
    ) -> None:
        self.app_repo = app_repo
        self.env_repo = env_repo
        self.revision_repo = revision_repo
        self.audit_repo = audit_repo

    def list_apps(self, device: Device) -> dict:
        apps = self.app_repo.list_by_account(device.account_id)
        return {
            "apps": [app_to_dict(a, self.env_repo.list_by_app(a.id)) for a in apps]
        }

    def create_app(self, device: Device, name: str) -> dict:
        existing = self.app_repo.get_by_account_and_name(device.account_id, name)
        if existing is not None:
            raise AppExistsError(name)

        now = datetime.now(timezone.utc)
        app = App(
            account_id=device.account_id,
            name=name,
            created_at=now,
            updated_at=now,
        )
        self.app_repo.create(app)

        self.audit_repo.log(
            AuditAction.APP_CREATED, device.account_id, device.id,
            app_name=name, created_at=now,
        )

        return app_to_dict(app)

    def list_envs(self, device: Device, app_name: str) -> dict:
        app = self.app_repo.get_by_account_and_name(device.account_id, app_name)
        if app is None:
            raise AppNotFoundError(app_name)

        envs = self.env_repo.list_by_app(app.id)
        return {"environments": [env_to_dict(e) for e in envs]}

    def create_env(self, device: Device, app_name: str, env_name: str) -> dict:
        # No copy_from here: the server must never copy blobs between
        # environments — ciphertext is bound to app|env, so a byte copy is
        # exactly the substitution attack the binding exists to prevent.
        app = self.app_repo.get_by_account_and_name(device.account_id, app_name)
        if app is None:
            raise AppNotFoundError(app_name)

        existing = self.env_repo.get_by_app_and_name(app.id, env_name)
        if existing is not None:
            raise EnvExistsError(env_name)

        now = datetime.now(timezone.utc)
        env = Environment(
            app_id=app.id,
            name=env_name,
            created_at=now,
            updated_at=now,
        )
        self.env_repo.create(env)

        self.audit_repo.log(
            AuditAction.ENV_CREATED, device.account_id, device.id,
            app_name=app_name, env_name=env_name, created_at=now,
        )

        return env_to_dict(env)

    def delete_app(self, device: Device, name: str) -> dict:
        app = self.app_repo.get_by_account_and_name(device.account_id, name)
        if app is None:
            raise AppNotFoundError(name)

        now = datetime.now(timezone.utc)
        self.audit_repo.log(
            AuditAction.APP_DELETED, device.account_id, device.id,
            app_name=name, created_at=now,
        )

        self.app_repo.delete(app)

        return {"ok": True}

    def delete_env(self, device: Device, app_name: str, env_name: str) -> dict:
        app = self.app_repo.get_by_account_and_name(device.account_id, app_name)
        if app is None:
            raise AppNotFoundError(app_name)

        environment = self.env_repo.get_by_app_and_name(app.id, env_name)
        if environment is None:
            raise EnvNotFoundError(env_name)

        now = datetime.now(timezone.utc)
        self.audit_repo.log(
            AuditAction.ENV_DELETED, device.account_id, device.id,
            app_name=app_name, env_name=env_name, created_at=now,
        )

        self.env_repo.delete(environment)

        return {"ok": True}


def get_app_service(db: InMemoryDB) -> AppService:
    return AppService(
        AppRepository(db), EnvironmentRepository(db), RevisionRepository(db), AuditRepository(db),
    )
