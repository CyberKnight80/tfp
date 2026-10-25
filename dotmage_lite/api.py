"""In-process "HTTP API" (ported from src/api/v1/*/routes.py).

Each method is one former route handler: resolve the device from its token,
apply the same role/scope guards as the FastAPI dependencies, call the service.
"""

from __future__ import annotations

from dotmage_lite.auth import require_device_token, require_editor, require_owner
from dotmage_lite.calculations import check_device_scope
from dotmage_lite.db import InMemoryDB
from dotmage_lite.models import Device
from dotmage_lite.repositories import DeviceRepository, UserRepository
from dotmage_lite.services.account_service import get_account_service
from dotmage_lite.services.app_service import get_app_service
from dotmage_lite.services.audit_service import get_audit_service
from dotmage_lite.services.auth_service import get_auth_service
from dotmage_lite.services.device_service import get_device_service
from dotmage_lite.services.revision_service import get_revision_service
from dotmage_lite.services.rotation_service import get_rotation_service
from dotmage_lite.services.user_service import get_user_service


class Api:
    def __init__(self, db: InMemoryDB) -> None:
        self.db = db

    def _device(self, token: str | None) -> Device:
        return require_device_token(token, DeviceRepository(self.db))

    def _editor(self, token: str | None) -> Device:
        device = self._device(token)
        require_editor(device, UserRepository(self.db))
        return device

    def _owner(self, token: str | None) -> Device:
        device = self._device(token)
        require_owner(device, UserRepository(self.db))
        return device

    # -- account / auth ---------------------------------------------------- #

    def init_account(self, owner_name: str) -> dict:
        return get_account_service(self.db).init_account(owner_name)

    def register_with_bootstrap(self, bootstrap_secret: str, device_name: str) -> dict:
        return get_auth_service(self.db).register_device_with_bootstrap(
            bootstrap_secret, device_name
        )

    def register_device(self, enrollment_token: str, device_name: str) -> dict:
        return get_auth_service(self.db).register_device(enrollment_token, device_name)

    # -- apps / envs ------------------------------------------------------- #

    def list_apps(self, token: str | None) -> dict:
        return get_app_service(self.db).list_apps(self._device(token))

    def create_app(self, token: str | None, name: str) -> dict:
        return get_app_service(self.db).create_app(self._editor(token), name)

    def delete_app(self, token: str | None, name: str) -> dict:
        return get_app_service(self.db).delete_app(self._owner(token), name)

    def list_envs(self, token: str | None, app: str) -> dict:
        return get_app_service(self.db).list_envs(self._device(token), app)

    def create_env(self, token: str | None, app: str, env: str) -> dict:
        return get_app_service(self.db).create_env(self._editor(token), app, env)

    def delete_env(self, token: str | None, app: str, env: str) -> dict:
        return get_app_service(self.db).delete_env(self._owner(token), app, env)

    # -- revisions --------------------------------------------------------- #

    def push_revision(
        self, token: str | None, app: str, env: str, *,
        blob: str, content_hash: str | None, parent_rev: int,
    ) -> dict:
        device = self._editor(token)
        check_device_scope(device, app, env)
        return get_revision_service(self.db).push(
            device, app, env, blob=blob, content_hash=content_hash, parent_rev=parent_rev,
        )

    def get_revision(self, token: str | None, app: str, env: str, rev: str) -> dict:
        device = self._device(token)
        check_device_scope(device, app, env)
        return get_revision_service(self.db).get_revision(device, app, env, rev)

    def list_revisions(self, token: str | None, app: str, env: str) -> dict:
        device = self._device(token)
        check_device_scope(device, app, env)
        return get_revision_service(self.db).list_revisions(device, app, env)

    def rollback(self, token: str | None, app: str, env: str, to_rev: int) -> dict:
        device = self._editor(token)
        check_device_scope(device, app, env)
        return get_revision_service(self.db).rollback(device, app, env, to_rev)

    # -- devices ----------------------------------------------------------- #

    def list_devices(self, token: str | None) -> dict:
        return get_device_service(self.db).list_devices(self._device(token))

    def revoke_device(self, token: str | None, device_id: str) -> dict:
        return get_device_service(self.db).revoke_device(self._device(token), device_id)

    def enroll_token(self, token: str | None, name: str, ttl: str) -> dict:
        return get_device_service(self.db).create_enroll_token(
            self._device(token), name, ttl, "device"
        )

    def ci_token(self, token: str | None, app: str, env: str, ttl: str) -> dict:
        return get_device_service(self.db).create_ci_token(self._device(token), app, env, ttl)

    # -- team -------------------------------------------------------------- #

    def list_users(self, token: str | None) -> dict:
        return get_user_service(self.db).list_users(self._device(token))

    def invite(self, token: str | None, **body) -> dict:
        return get_user_service(self.db).invite(self._owner(token), **body)

    def redeem(self, invitation_id: str, redeem_secret: str) -> dict:
        return get_user_service(self.db).redeem(invitation_id, redeem_secret)

    def complete_invitation(
        self, invitation_id: str, redeem_secret: str, device_name: str
    ) -> dict:
        return get_user_service(self.db).complete(invitation_id, redeem_secret, device_name)

    def change_role(self, token: str | None, user_id: str, role: str) -> dict:
        return get_user_service(self.db).change_role(self._owner(token), user_id, role)

    def remove_user(self, token: str | None, user_id: str) -> dict:
        return get_user_service(self.db).remove_user(self._owner(token), user_id)

    # -- rotation ---------------------------------------------------------- #

    def rotate_begin(self, token: str | None, new_key_gen: int) -> dict:
        return get_rotation_service(self.db).begin(self._owner(token), new_key_gen)

    def rotate_status(self, token: str | None) -> dict:
        return get_rotation_service(self.db).status(self._owner(token))

    def rotate_put_blob(
        self, token: str | None, app: str, env: str, rev: int, *, blob: str, key_gen: int,
    ) -> dict:
        return get_rotation_service(self.db).put_blob(
            self._owner(token), app, env, rev, blob=blob, key_gen=key_gen,
        )

    def rotate_complete(self, token: str | None) -> dict:
        return get_rotation_service(self.db).complete(self._owner(token))

    # -- audit ------------------------------------------------------------- #

    def audit(
        self, token: str | None, app: str | None = None, env: str | None = None,
        limit: int = 100,
    ) -> dict:
        return get_audit_service(self.db).list_events(
            self._device(token), app_name=app, env_name=env, limit=limit,
        )
