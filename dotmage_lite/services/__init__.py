"""The service layer as one value: what `Api` needs from everything below it."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable

from dotmage_lite.db import InMemoryDB
from dotmage_lite.models import Device, Invitation, User
from dotmage_lite.repositories import (
    AccountRepository,
    AppRepository,
    AuditRepository,
    EnvironmentRepository,
    Repository,
    RevisionRepository,
)
from dotmage_lite.services.access_service import AccessService
from dotmage_lite.services.account_service import AccountService
from dotmage_lite.services.app_service import AppService
from dotmage_lite.services.audit_service import AuditService
from dotmage_lite.services.auth_service import AuthService
from dotmage_lite.services.device_service import DeviceService
from dotmage_lite.services.revision_service import RevisionService
from dotmage_lite.services.rotation_service import RotationService
from dotmage_lite.services.user_service import UserService
from dotmage_lite.settings import Settings
from dotmage_lite.tokens import TokenGenerator


@dataclass(frozen=True)
class Services:
    access: AccessService
    account: AccountService
    auth: AuthService
    app: AppService
    revision: RevisionService
    device: DeviceService
    user: UserService
    rotation: RotationService
    audit: AuditService


def build_services(
    db: InMemoryDB,
    *,
    clock: Callable[[], datetime],
    settings: Settings,
    tokens: TokenGenerator,
) -> Services:
    token_ttl = timedelta(seconds=settings.token_ttl_seconds)
    accounts, apps, envs = AccountRepository(db), AppRepository(db), EnvironmentRepository(db)
    revisions, audit = RevisionRepository(db), AuditRepository(db)
    devices, users = Repository[Device](db.devices), Repository[User](db.users)
    invitations = Repository[Invitation](db.invitations)
    return Services(
        access=AccessService(devices, users, clock),
        account=AccountService(accounts, users, audit, tokens),
        auth=AuthService(accounts, devices, users, audit, tokens, token_ttl),
        app=AppService(apps, envs, audit),
        revision=RevisionService(accounts, apps, envs, revisions, audit),
        device=DeviceService(devices, audit, tokens),
        user=UserService(accounts, users, invitations, devices, audit, tokens, token_ttl),
        rotation=RotationService(accounts, apps, envs, revisions, users, audit),
        audit=AuditService(audit, users),
    )
