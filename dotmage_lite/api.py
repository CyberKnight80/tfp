"""In-process "HTTP API" (ported from src/api/v1/*/routes.py).

Each method is one former route handler: read the clock once, resolve the
device from its token, apply the same role/scope guards as the FastAPI
dependencies and call the service with explicit arguments (who, when, what).

This is the edge of the system: the clock, the settings and the token
generator are injected here and nowhere else.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Callable

from dotmage_lite.auth import require_device_token, require_editor, require_owner
from dotmage_lite.calculations import actor_of, check_device_scope
from dotmage_lite.db import InMemoryDB
from dotmage_lite.models import Device
from dotmage_lite.repositories import (
    AccountRepository,
    AppRepository,
    AuditRepository,
    DeviceRepository,
    EnvironmentRepository,
    InvitationRepository,
    RevisionRepository,
    UserRepository,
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
        self.devices, self.users = DeviceRepository(db), UserRepository(db)
        invitations = InvitationRepository(db)

        self.account_service = AccountService(accounts, self.users, audit, tokens)
        self.auth_service = AuthService(accounts, self.devices, audit, self.users, tokens, token_ttl)
        self.app_service = AppService(apps, envs, audit)
        self.revision_service = RevisionService(apps, envs, revisions, audit, accounts)
        self.device_service = DeviceService(self.devices, audit, tokens)
        self.user_service = UserService(
            accounts, self.users, invitations, self.devices, audit, tokens, token_ttl
        )
        self.rotation_service = RotationService(accounts, apps, envs, revisions, audit, self.users)
        self.audit_service = AuditService(audit)

    def _device(self, token: str | None, now: datetime) -> Device:
        return require_device_token(token, self.devices, now)

    def _editor(self, token: str | None, now: datetime) -> Device:
        device = self._device(token, now)
        require_editor(device, self.users)
        return device

    def _owner(self, token: str | None, now: datetime) -> Device:
        device = self._device(token, now)
        require_owner(device, self.users)
        return device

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
        now = self.clock()
        return self.app_service.list_apps(actor_of(self._device(token, now)))

    def create_app(self, token: str | None, name: str) -> dict:
        now = self.clock()
        return self.app_service.create_app(actor_of(self._editor(token, now)), name, now=now)

    def delete_app(self, token: str | None, name: str) -> dict:
        now = self.clock()
        return self.app_service.delete_app(actor_of(self._owner(token, now)), name, now=now)

    def list_envs(self, token: str | None, app: str) -> dict:
        now = self.clock()
        return self.app_service.list_envs(actor_of(self._device(token, now)), app)

    def create_env(self, token: str | None, app: str, env: str) -> dict:
        now = self.clock()
        return self.app_service.create_env(actor_of(self._editor(token, now)), app, env, now=now)

    def delete_env(self, token: str | None, app: str, env: str) -> dict:
        now = self.clock()
        return self.app_service.delete_env(actor_of(self._owner(token, now)), app, env, now=now)

    # -- revisions --------------------------------------------------------- #

    def push_revision(
        self, token: str | None, app: str, env: str, *,
        blob: str, content_hash: str | None, parent_rev: int,
    ) -> dict:
        now = self.clock()
        device = self._editor(token, now)
        check_device_scope(device, app, env)
        return self.revision_service.push(
            actor_of(device), app, env,
            blob=blob, content_hash=content_hash, parent_rev=parent_rev, now=now,
        )

    def get_revision(self, token: str | None, app: str, env: str, rev: str) -> dict:
        now = self.clock()
        device = self._device(token, now)
        check_device_scope(device, app, env)
        return self.revision_service.get_revision(actor_of(device), app, env, rev, now=now)

    def list_revisions(self, token: str | None, app: str, env: str) -> dict:
        now = self.clock()
        device = self._device(token, now)
        check_device_scope(device, app, env)
        return self.revision_service.list_revisions(actor_of(device), app, env)

    def rollback(self, token: str | None, app: str, env: str, to_rev: int) -> dict:
        now = self.clock()
        device = self._editor(token, now)
        check_device_scope(device, app, env)
        return self.revision_service.rollback(actor_of(device), app, env, to_rev, now=now)

    # -- devices ----------------------------------------------------------- #

    def list_devices(self, token: str | None) -> dict:
        now = self.clock()
        return self.device_service.list_devices(actor_of(self._device(token, now)))

    def revoke_device(self, token: str | None, device_id: str) -> dict:
        now = self.clock()
        return self.device_service.revoke_device(
            actor_of(self._device(token, now)), device_id, now=now
        )

    def enroll_token(self, token: str | None, name: str, ttl: str) -> dict:
        now = self.clock()
        return self.device_service.create_enroll_token(
            actor_of(self._device(token, now)), name, ttl, "device", now=now
        )

    def ci_token(self, token: str | None, app: str, env: str, ttl: str) -> dict:
        now = self.clock()
        return self.device_service.create_ci_token(
            actor_of(self._device(token, now)), app, env, ttl, now=now
        )

    # -- team -------------------------------------------------------------- #

    def list_users(self, token: str | None) -> dict:
        now = self.clock()
        return self.user_service.list_users(actor_of(self._device(token, now)), now=now)

    def invite(self, token: str | None, **body) -> dict:
        now = self.clock()
        return self.user_service.invite(actor_of(self._owner(token, now)), **body, now=now)

    def redeem(self, invitation_id: str, redeem_secret: str) -> dict:
        return self.user_service.redeem(invitation_id, redeem_secret, now=self.clock())

    def complete_invitation(
        self, invitation_id: str, redeem_secret: str, device_name: str
    ) -> dict:
        return self.user_service.complete(
            invitation_id, redeem_secret, device_name, now=self.clock()
        )

    def change_role(self, token: str | None, user_id: str, role: str) -> dict:
        now = self.clock()
        return self.user_service.change_role(
            actor_of(self._owner(token, now)), user_id, role, now=now
        )

    def remove_user(self, token: str | None, user_id: str) -> dict:
        now = self.clock()
        return self.user_service.remove_user(actor_of(self._owner(token, now)), user_id, now=now)

    # -- rotation ---------------------------------------------------------- #

    def rotate_begin(self, token: str | None, new_key_gen: int) -> dict:
        now = self.clock()
        return self.rotation_service.begin(actor_of(self._owner(token, now)), new_key_gen, now=now)

    def rotate_status(self, token: str | None) -> dict:
        now = self.clock()
        return self.rotation_service.status(actor_of(self._owner(token, now)))

    def rotate_put_blob(
        self, token: str | None, app: str, env: str, rev: int, *, blob: str, key_gen: int,
    ) -> dict:
        now = self.clock()
        return self.rotation_service.put_blob(
            actor_of(self._owner(token, now)), app, env, rev, blob=blob, key_gen=key_gen, now=now,
        )

    def rotate_complete(self, token: str | None) -> dict:
        now = self.clock()
        return self.rotation_service.complete(actor_of(self._owner(token, now)), now=now)

    # -- audit ------------------------------------------------------------- #

    def audit(
        self, token: str | None, app: str | None = None, env: str | None = None,
        limit: int = 100,
    ) -> dict:
        now = self.clock()
        return self.audit_service.list_events(
            actor_of(self._device(token, now)), app_name=app, env_name=env, limit=limit,
        )
