"""App & environment business logic."""

from __future__ import annotations

from datetime import datetime

from dotmage_lite.audit import AuditAction
from dotmage_lite.constructors import audit_event, new_app, new_environment
from dotmage_lite.domain.query import required
from dotmage_lite.domain.views import app_to_dict, env_to_dict
from dotmage_lite.exceptions import (
    AppExistsError,
    AppNotFoundError,
    EnvExistsError,
    EnvNotFoundError,
)
from dotmage_lite.models import Actor, App, Environment
from dotmage_lite.repositories import (
    AppRepository,
    AuditRepository,
    EnvironmentRepository,
)


class AppService:
    def __init__(
        self,
        apps: AppRepository,
        envs: EnvironmentRepository,
        audit: AuditRepository,
    ) -> None:
        self.apps = apps
        self.envs = envs
        self.audit = audit

    def _app(self, actor: Actor, name: str) -> App:
        return required(self.apps.find(account_id=actor.account_id, name=name), AppNotFoundError(name))

    def _envs(self, app: App) -> list[Environment]:
        return self.envs.filter(app_id=app.id, order_by="name")

    def list_apps(self, actor: Actor) -> dict:
        apps = self.apps.filter(account_id=actor.account_id, order_by="name")
        return {"apps": [app_to_dict(a, self._envs(a)) for a in apps]}

    def create_app(self, actor: Actor, name: str, *, now: datetime) -> dict:
        if self.apps.find(account_id=actor.account_id, name=name) is not None:
            raise AppExistsError(name)

        app = self.apps.save(new_app(actor.account_id, name, now=now))
        self.audit.save(audit_event(AuditAction.APP_CREATED, actor, now=now, app_name=name))
        return app_to_dict(app)

    def list_envs(self, actor: Actor, app_name: str) -> dict:
        return {"environments": [env_to_dict(e) for e in self._envs(self._app(actor, app_name))]}

    def create_env(self, actor: Actor, app_name: str, env_name: str, *, now: datetime) -> dict:
        # No copy_from here: the server must never copy blobs between
        # environments — ciphertext is bound to app|env, so a byte copy is
        # exactly the substitution attack the binding exists to prevent.
        app = self._app(actor, app_name)
        if self.envs.find(app_id=app.id, name=env_name) is not None:
            raise EnvExistsError(env_name)

        env = self.envs.save(new_environment(app.id, env_name, now=now))
        self.audit.save(audit_event(
            AuditAction.ENV_CREATED, actor, now=now, app_name=app_name, env_name=env_name,
        ))
        return env_to_dict(env)

    def delete_app(self, actor: Actor, name: str, *, now: datetime) -> dict:
        app = self._app(actor, name)
        self.audit.save(audit_event(AuditAction.APP_DELETED, actor, now=now, app_name=name))
        self.apps.remove(app)
        return {"ok": True}

    def delete_env(self, actor: Actor, app_name: str, env_name: str, *, now: datetime) -> dict:
        app = self._app(actor, app_name)
        env = required(self.envs.find(app_id=app.id, name=env_name), EnvNotFoundError(env_name))
        self.audit.save(audit_event(
            AuditAction.ENV_DELETED, actor, now=now, app_name=app_name, env_name=env_name,
        ))
        self.envs.remove(env)
        return {"ok": True}
