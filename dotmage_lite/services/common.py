"""Small actions shared by several services (were copied between them)."""

from __future__ import annotations

from typing import Callable

from dotmage_lite.domain.query import required
from dotmage_lite.exceptions import AppOrEnvNotFoundError, RevisionNotFoundError
from dotmage_lite.models import App, Device, Environment, Revision
from dotmage_lite.repositories import Repository
from dotmage_lite.tokens import TokenGenerator


def resolve_env(
    apps: Repository[App], envs: Repository[Environment],
    account_id: str, app_name: str, env_name: str,
) -> tuple[App, Environment]:
    """App + environment by name (was four copies: RevisionService._resolve_env,
    inline in push, inline in RotationService.put_blob, AppService)."""
    app = required(apps.find(account_id=account_id, name=app_name), AppOrEnvNotFoundError())
    env = required(envs.find(app_id=app.id, name=env_name), AppOrEnvNotFoundError())
    return app, env


def find_revision(revisions: Repository[Revision], env: Environment, rev_number: int) -> Revision:
    return required(
        revisions.find(environment_id=env.id, rev_number=rev_number),
        RevisionNotFoundError(rev_number),
    )


def issue_device(
    tokens: TokenGenerator,
    devices: Repository[Device],
    build: Callable[..., Device],
) -> tuple[Device, str, str]:
    """Generate a device + refresh token pair, build the device with their
    hashes and store it. `build` is any constructor taking `token_hash` and
    `refresh_hash` (new_device, ci_device, ...) — the one thing that differed
    between the bootstrap, enrollment, invitation and CI flows."""
    raw_token, token_hash = tokens.device()
    raw_refresh, refresh_hash = tokens.refresh()
    device = devices.save(build(token_hash=token_hash, refresh_hash=refresh_hash))
    return device, raw_token, raw_refresh
