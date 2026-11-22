"""In-process "HTTP API" (ported from src/api/v1/*/routes.py).

Each method is one former route handler. The shared part of every handler —
read the clock once, authenticate the device, check its role and scope,
narrow it down to an Actor — is done by `AccessService.authorize`; what is left
in each handler is the call to the service with explicit arguments.

This is the edge of the system: the clock, the settings and the token
generator arrive here from the composition root (bootstrap.py).
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Callable

from dotmage_lite.services import build_services

if TYPE_CHECKING:
    from dotmage_lite.db import InMemoryDB
    from dotmage_lite.settings import Settings
    from dotmage_lite.tokens import TokenGenerator


class Api:
    def __init__(
        self,
        db: InMemoryDB,
        *,
        clock: Callable[[], datetime],
        settings: Settings,
        tokens: TokenGenerator,
    ) -> None:
        self.db = db
        self.clock = clock
        self.services = build_services(db, clock=clock, settings=settings, tokens=tokens)

    # -- account / auth ---------------------------------------------------- #

    def init_account(self, owner_name: str) -> dict:
        return self.services.account.init_account(owner_name, now=self.clock())

    def register_with_bootstrap(self, bootstrap_secret: str, device_name: str) -> dict:
        return self.services.auth.register_device_with_bootstrap(
            bootstrap_secret, device_name, now=self.clock()
        )

    def register_device(self, enrollment_token: str, device_name: str) -> dict:
        return self.services.auth.register_device(enrollment_token, device_name, now=self.clock())

    # -- apps / envs ------------------------------------------------------- #

    def list_apps(self, token: str | None) -> dict:
        actor, _ = self.services.access.authorize(token)
        return self.services.app.list_apps(actor)

    def create_app(self, token: str | None, name: str) -> dict:
        actor, now = self.services.access.authorize(token, role="editor")
        return self.services.app.create_app(actor, name, now=now)

    def delete_app(self, token: str | None, name: str) -> dict:
        actor, now = self.services.access.authorize(token, role="owner")
        return self.services.app.delete_app(actor, name, now=now)

    def list_envs(self, token: str | None, app: str) -> dict:
        actor, _ = self.services.access.authorize(token)
        return self.services.app.list_envs(actor, app)

    def create_env(self, token: str | None, app: str, env: str) -> dict:
        actor, now = self.services.access.authorize(token, role="editor")
        return self.services.app.create_env(actor, app, env, now=now)

    def delete_env(self, token: str | None, app: str, env: str) -> dict:
        actor, now = self.services.access.authorize(token, role="owner")
        return self.services.app.delete_env(actor, app, env, now=now)

    # -- revisions --------------------------------------------------------- #

    def push_revision(
        self, token: str | None, app: str, env: str, *,
        blob: str, content_hash: str | None, parent_rev: int,
    ) -> dict:
        actor, now = self.services.access.authorize(token, role="editor", scope=(app, env))
        return self.services.revision.push(
            actor, app, env, blob=blob, content_hash=content_hash, parent_rev=parent_rev, now=now,
        )

    def get_revision(self, token: str | None, app: str, env: str, rev: str) -> dict:
        actor, now = self.services.access.authorize(token, scope=(app, env))
        return self.services.revision.get_revision(actor, app, env, rev, now=now)

    def list_revisions(self, token: str | None, app: str, env: str) -> dict:
        actor, _ = self.services.access.authorize(token, scope=(app, env))
        return self.services.revision.list_revisions(actor, app, env)

    def rollback(self, token: str | None, app: str, env: str, to_rev: int) -> dict:
        actor, now = self.services.access.authorize(token, role="editor", scope=(app, env))
        return self.services.revision.rollback(actor, app, env, to_rev, now=now)

    # -- devices ----------------------------------------------------------- #

    def list_devices(self, token: str | None) -> dict:
        actor, _ = self.services.access.authorize(token)
        return self.services.device.list_devices(actor)

    def revoke_device(self, token: str | None, device_id: str) -> dict:
        actor, now = self.services.access.authorize(token)
        return self.services.device.revoke_device(actor, device_id, now=now)

    def enroll_token(self, token: str | None, name: str, ttl: str) -> dict:
        actor, now = self.services.access.authorize(token)
        return self.services.device.create_enroll_token(actor, name, ttl, "device", now=now)

    def ci_token(self, token: str | None, app: str, env: str, ttl: str) -> dict:
        actor, now = self.services.access.authorize(token)
        return self.services.device.create_ci_token(actor, app, env, ttl, now=now)

    # -- team -------------------------------------------------------------- #

    def list_users(self, token: str | None) -> dict:
        actor, now = self.services.access.authorize(token)
        return self.services.user.list_users(actor, now=now)

    def invite(self, token: str | None, **body) -> dict:
        actor, now = self.services.access.authorize(token, role="owner")
        return self.services.user.invite(actor, **body, now=now)

    def redeem(self, invitation_id: str, redeem_secret: str) -> dict:
        return self.services.user.redeem(invitation_id, redeem_secret, now=self.clock())

    def complete_invitation(
        self, invitation_id: str, redeem_secret: str, device_name: str
    ) -> dict:
        return self.services.user.complete(
            invitation_id, redeem_secret, device_name, now=self.clock()
        )

    def change_role(self, token: str | None, user_id: str, role: str) -> dict:
        actor, now = self.services.access.authorize(token, role="owner")
        return self.services.user.change_role(actor, user_id, role, now=now)

    def remove_user(self, token: str | None, user_id: str) -> dict:
        actor, now = self.services.access.authorize(token, role="owner")
        return self.services.user.remove_user(actor, user_id, now=now)

    # -- rotation ---------------------------------------------------------- #

    def rotate_begin(self, token: str | None, new_key_gen: int) -> dict:
        actor, now = self.services.access.authorize(token, role="owner")
        return self.services.rotation.begin(actor, new_key_gen, now=now)

    def rotate_status(self, token: str | None) -> dict:
        actor, _ = self.services.access.authorize(token, role="owner")
        return self.services.rotation.status(actor)

    def rotate_put_blob(
        self, token: str | None, app: str, env: str, rev: int, *, blob: str, key_gen: int,
    ) -> dict:
        actor, now = self.services.access.authorize(token, role="owner")
        return self.services.rotation.put_blob(
            actor, app, env, rev, blob=blob, key_gen=key_gen, now=now,
        )

    def rotate_complete(self, token: str | None) -> dict:
        actor, now = self.services.access.authorize(token, role="owner")
        return self.services.rotation.complete(actor, now=now)

    # -- audit ------------------------------------------------------------- #

    def audit(
        self, token: str | None, app: str | None = None, env: str | None = None,
        limit: int = 100,
    ) -> dict:
        actor, _ = self.services.access.authorize(token)
        return self.services.audit.list_events(actor, app_name=app, env_name=env, limit=limit)
