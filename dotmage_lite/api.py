"""In-process "HTTP API" (ported from src/api/v1/*/routes.py).

Each method is one former route handler. The shared part of every handler —
read the clock once, authenticate the device, check its role and scope,
narrow it down to an Actor — is generalised into `_request`; what is left in
each handler is the call to the service with explicit arguments.

This is the edge of the system: the clock, the settings and the token
generator are injected here and nowhere else.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Callable

from dotmage_lite.auth import require_device_token, require_role
from dotmage_lite.db import InMemoryDB
from dotmage_lite.domain.access import actor_of, check_device_scope
from dotmage_lite.models import Actor, Device, Invitation, User
from dotmage_lite.repositories import (
    AccountRepository,
    AppRepository,
    AuditRepository,
    EnvironmentRepository,
    Repository,
    RevisionRepository,
)
from dotmage_lite.services.account_service import AccountService
from dotmage_lite.services.app_service import AppService
from dotmage_lite.services.audit_service import AuditService
from dotmage_lite.services.auth_service import AuthService
from dotmage_lite.services.device_service import DeviceService
from dotmage_lite.services.revision_service import RevisionService
from dotmage_lite.services.rotation_service import RotationService
from dotmage_lite.services.user_service import UserService
from dotmage_lite.settings import Settings, utc_now
from dotmage_lite.tokens import TokenGenerator


class Api:
    def __init__(
        self,
        db: InMemoryDB,
        *,
        clock: Callable[[], datetime] = utc_now,
        settings: Settings = Settings(),
        tokens: TokenGenerator = TokenGenerator(),
    ) -> None:
        self.db = db
        self.clock = clock
        token_ttl = timedelta(seconds=settings.token_ttl_seconds)

        accounts, apps, envs = AccountRepository(db), AppRepository(db), EnvironmentRepository(db)
        revisions, audit = RevisionRepository(db), AuditRepository(db)
        self.devices = Repository[Device](db.devices)
        self.users = Repository[User](db.users)
        invitations = Repository[Invitation](db.invitations)

        self.account_service = AccountService(accounts, self.users, audit, tokens)
        self.auth_service = AuthService(accounts, self.devices, self.users, audit, tokens, token_ttl)
        self.app_service = AppService(apps, envs, audit)
        self.revision_service = RevisionService(accounts, apps, envs, revisions, audit)
        self.device_service = DeviceService(self.devices, audit, tokens)
        self.user_service = UserService(
            accounts, self.users, invitations, self.devices, audit, tokens, token_ttl
        )
        self.rotation_service = RotationService(accounts, apps, envs, revisions, self.users, audit)
        self.audit_service = AuditService(audit)

    def _request(
        self, token: str | None, *, role: str | None = None, scope: tuple[str, str] | None = None,
    ) -> tuple[Actor, datetime]:
        """One request: the time it happens at and who makes it."""
        now = self.clock()
        device = require_device_token(token, self.devices, now)
        if role is not None:
            require_role(device, self.users, role)
        if scope is not None:
            check_device_scope(device, *scope)
        return actor_of(device), now

    # -- account / auth ---------------------------------------------------- #

    def init_account(self, owner_name: str) -> dict:
        return self.account_service.init_account(owner_name, now=self.clock())

    def register_with_bootstrap(self, bootstrap_secret: str, device_name: str) -> dict:
        return self.auth_service.register_device_with_bootstrap(
            bootstrap_secret, device_name, now=self.clock()
        )

    def register_device(self, enrollment_token: str, device_name: str) -> dict:
        return self.auth_service.register_device(enrollment_token, device_name, now=self.clock())

    # -- apps / envs ------------------------------------------------------- #

    def list_apps(self, token: str | None) -> dict:
        actor, _ = self._request(token)
        return self.app_service.list_apps(actor)

    def create_app(self, token: str | None, name: str) -> dict:
        actor, now = self._request(token, role="editor")
        return self.app_service.create_app(actor, name, now=now)

    def delete_app(self, token: str | None, name: str) -> dict:
        actor, now = self._request(token, role="owner")
        return self.app_service.delete_app(actor, name, now=now)

    def list_envs(self, token: str | None, app: str) -> dict:
        actor, _ = self._request(token)
        return self.app_service.list_envs(actor, app)

    def create_env(self, token: str | None, app: str, env: str) -> dict:
        actor, now = self._request(token, role="editor")
        return self.app_service.create_env(actor, app, env, now=now)

    def delete_env(self, token: str | None, app: str, env: str) -> dict:
        actor, now = self._request(token, role="owner")
        return self.app_service.delete_env(actor, app, env, now=now)

    # -- revisions --------------------------------------------------------- #

    def push_revision(
        self, token: str | None, app: str, env: str, *,
        blob: str, content_hash: str | None, parent_rev: int,
    ) -> dict:
        actor, now = self._request(token, role="editor", scope=(app, env))
        return self.revision_service.push(
            actor, app, env, blob=blob, content_hash=content_hash, parent_rev=parent_rev, now=now,
        )

    def get_revision(self, token: str | None, app: str, env: str, rev: str) -> dict:
        actor, now = self._request(token, scope=(app, env))
        return self.revision_service.get_revision(actor, app, env, rev, now=now)

    def list_revisions(self, token: str | None, app: str, env: str) -> dict:
        actor, _ = self._request(token, scope=(app, env))
        return self.revision_service.list_revisions(actor, app, env)

    def rollback(self, token: str | None, app: str, env: str, to_rev: int) -> dict:
        actor, now = self._request(token, role="editor", scope=(app, env))
        return self.revision_service.rollback(actor, app, env, to_rev, now=now)

    # -- devices ----------------------------------------------------------- #

    def list_devices(self, token: str | None) -> dict:
        actor, _ = self._request(token)
        return self.device_service.list_devices(actor)

    def revoke_device(self, token: str | None, device_id: str) -> dict:
        actor, now = self._request(token)
        return self.device_service.revoke_device(actor, device_id, now=now)

    def enroll_token(self, token: str | None, name: str, ttl: str) -> dict:
        actor, now = self._request(token)
        return self.device_service.create_enroll_token(actor, name, ttl, "device", now=now)

    def ci_token(self, token: str | None, app: str, env: str, ttl: str) -> dict:
        actor, now = self._request(token)
        return self.device_service.create_ci_token(actor, app, env, ttl, now=now)

    # -- team -------------------------------------------------------------- #

    def list_users(self, token: str | None) -> dict:
        actor, now = self._request(token)
        return self.user_service.list_users(actor, now=now)

    def invite(self, token: str | None, **body) -> dict:
        actor, now = self._request(token, role="owner")
        return self.user_service.invite(actor, **body, now=now)

    def redeem(self, invitation_id: str, redeem_secret: str) -> dict:
        return self.user_service.redeem(invitation_id, redeem_secret, now=self.clock())

    def complete_invitation(
        self, invitation_id: str, redeem_secret: str, device_name: str
    ) -> dict:
        return self.user_service.complete(
            invitation_id, redeem_secret, device_name, now=self.clock()
        )

    def change_role(self, token: str | None, user_id: str, role: str) -> dict:
        actor, now = self._request(token, role="owner")
        return self.user_service.change_role(actor, user_id, role, now=now)

    def remove_user(self, token: str | None, user_id: str) -> dict:
        actor, now = self._request(token, role="owner")
        return self.user_service.remove_user(actor, user_id, now=now)

    # -- rotation ---------------------------------------------------------- #

    def rotate_begin(self, token: str | None, new_key_gen: int) -> dict:
        actor, now = self._request(token, role="owner")
        return self.rotation_service.begin(actor, new_key_gen, now=now)

    def rotate_status(self, token: str | None) -> dict:
        actor, _ = self._request(token, role="owner")
        return self.rotation_service.status(actor)

    def rotate_put_blob(
        self, token: str | None, app: str, env: str, rev: int, *, blob: str, key_gen: int,
    ) -> dict:
        actor, now = self._request(token, role="owner")
        return self.rotation_service.put_blob(
            actor, app, env, rev, blob=blob, key_gen=key_gen, now=now,
        )

    def rotate_complete(self, token: str | None) -> dict:
        actor, now = self._request(token, role="owner")
        return self.rotation_service.complete(actor, now=now)

    # -- audit ------------------------------------------------------------- #

    def audit(
        self, token: str | None, app: str | None = None, env: str | None = None,
        limit: int = 100,
    ) -> dict:
        actor, _ = self._request(token)
        return self.audit_service.list_events(actor, app_name=app, env_name=env, limit=limit)
