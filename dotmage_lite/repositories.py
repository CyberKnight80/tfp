"""Repositories (ported from src/core/db/repository/*.py).

Same public methods as the SQLAlchemy originals, but the queries walk the
in-memory tables of `InMemoryDB` instead of issuing SQL.
"""

from __future__ import annotations

from datetime import datetime, timezone

from dotmage_lite.db import InMemoryDB
from dotmage_lite.models import (
    Account,
    App,
    AuditLog,
    Device,
    Environment,
    Invitation,
    Revision,
    User,
)


class AccountRepository:
    def __init__(self, db: InMemoryDB) -> None:
        self.db = db

    def get_account(self) -> Account | None:
        # Single-tenant server: there is at most one account.
        return next(iter(self.db.accounts.values()), None)

    def create(self, account: Account) -> Account:
        self.db.accounts[account.id] = account
        return account


class AppRepository:
    def __init__(self, db: InMemoryDB) -> None:
        self.db = db

    def get_by_account_and_name(self, account_id: str, name: str) -> App | None:
        for app in self.db.apps.values():
            if app.account_id == account_id and app.name == name:
                return app
        return None

    def list_by_account(self, account_id: str) -> list[App]:
        apps = [a for a in self.db.apps.values() if a.account_id == account_id]
        return sorted(apps, key=lambda a: a.name)

    def create(self, app: App) -> App:
        self.db.apps[app.id] = app
        return app

    def delete(self, app: App) -> None:
        # cascade="all, delete-orphan": environments and their revisions go too.
        for env in [e for e in self.db.environments.values() if e.app_id == app.id]:
            EnvironmentRepository(self.db).delete(env)
        del self.db.apps[app.id]


class EnvironmentRepository:
    def __init__(self, db: InMemoryDB) -> None:
        self.db = db

    def get_by_app_and_name(self, app_id: str, name: str) -> Environment | None:
        for env in self.db.environments.values():
            if env.app_id == app_id and env.name == name:
                return env
        return None

    def list_by_app(self, app_id: str) -> list[Environment]:
        envs = [e for e in self.db.environments.values() if e.app_id == app_id]
        return sorted(envs, key=lambda e: e.name)

    def create(self, env: Environment) -> Environment:
        self.db.environments[env.id] = env
        return env

    def delete(self, env: Environment) -> None:
        for rev in [r for r in self.db.revisions.values() if r.environment_id == env.id]:
            del self.db.revisions[rev.id]
        del self.db.environments[env.id]


class RevisionRepository:
    def __init__(self, db: InMemoryDB) -> None:
        self.db = db

    def create(self, rev: Revision) -> Revision:
        self.db.revisions[rev.id] = rev
        return rev

    def get_by_env_and_number(self, env_id: str, rev_number: int) -> Revision | None:
        for rev in self.db.revisions.values():
            if rev.environment_id == env_id and rev.rev_number == rev_number:
                return rev
        return None

    def list_by_env(self, env_id: str) -> list[Revision]:
        revs = [r for r in self.db.revisions.values() if r.environment_id == env_id]
        return sorted(revs, key=lambda r: r.rev_number, reverse=True)

    def list_stale(self, account_id: str, new_gen: int) -> list[tuple[Revision, str, str]]:
        """Revisions encrypted with a key generation older than *new_gen*,
        joined with their environment and app names."""
        rows = []
        for rev in self.db.revisions.values():
            env = self.db.environments[rev.environment_id]
            app = self.db.apps[env.app_id]
            if app.account_id == account_id and rev.key_gen < new_gen:
                rows.append((rev, env.name, app.name))
        rows.sort(key=lambda row: (row[2], row[1], row[0].rev_number))
        return rows


class DeviceRepository:
    def __init__(self, db: InMemoryDB) -> None:
        self.db = db

    def get_by_id(self, device_id: str) -> Device | None:
        return self.db.devices.get(device_id)

    def get_by_id_and_account(self, device_id: str, account_id: str) -> Device | None:
        device = self.db.devices.get(device_id)
        if device is None or device.account_id != account_id:
            return None
        return device

    def get_by_token_hash(self, token_hash: str) -> Device | None:
        for device in self.db.devices.values():
            if device.token_hash == token_hash:
                return device
        return None

    def list_by_account(self, account_id: str) -> list[Device]:
        devices = [d for d in self.db.devices.values() if d.account_id == account_id]
        return sorted(devices, key=lambda d: d.created_at)

    def create(self, device: Device) -> Device:
        self.db.devices[device.id] = device
        return device


class UserRepository:
    def __init__(self, db: InMemoryDB) -> None:
        self.db = db

    def get_by_id(self, user_id: str) -> User | None:
        return self.db.users.get(user_id)

    def get_by_account_and_name(self, account_id: str, name: str) -> User | None:
        for user in self.db.users.values():
            if user.account_id == account_id and user.name == name:
                return user
        return None

    def list_by_account(self, account_id: str) -> list[User]:
        users = [u for u in self.db.users.values() if u.account_id == account_id]
        return sorted(users, key=lambda u: u.created_at)

    def owner_of(self, account_id: str) -> User | None:
        """The first active owner — target for legacy (pre-team) writes."""
        for user in self.list_by_account(account_id):
            if user.role == "owner" and user.status == "active":
                return user
        return None

    def create(self, user: User) -> User:
        self.db.users[user.id] = user
        return user


class InvitationRepository:
    def __init__(self, db: InMemoryDB) -> None:
        self.db = db

    def get_by_id(self, invitation_id: str) -> Invitation | None:
        return self.db.invitations.get(invitation_id)

    def list_pending(self, account_id: str) -> list[Invitation]:
        invs = [
            i for i in self.db.invitations.values()
            if i.account_id == account_id and i.status in ("pending", "redeeming")
        ]
        return sorted(invs, key=lambda i: i.created_at)

    def create(self, invitation: Invitation) -> Invitation:
        self.db.invitations[invitation.id] = invitation
        return invitation


class AuditRepository:
    def __init__(self, db: InMemoryDB) -> None:
        self.db = db

    def log(
        self,
        action: str,
        account_id: str,
        device_id: str | None = None,
        *,
        app_name: str | None = None,
        env_name: str | None = None,
        rev_number: int | None = None,
        meta: str | None = None,
        created_at: datetime | None = None,
        user_id: str | None = None,
    ) -> AuditLog:
        # Team mode (spec E.9): attribute the acting user via the device row.
        if user_id is None and device_id is not None:
            device = self.db.devices.get(device_id)
            user_id = device.user_id if device is not None else None
        entry = AuditLog(
            account_id=account_id,
            device_id=device_id,
            action=action,
            app_name=app_name,
            env_name=env_name,
            rev_number=rev_number,
            meta=meta,
            created_at=created_at or datetime.now(timezone.utc),
            user_id=user_id,
        )
        self.db.audit_log[entry.id] = entry
        return entry

    def list_for_account(
        self,
        account_id: str,
        *,
        app_name: str | None = None,
        env_name: str | None = None,
        limit: int = 100,
    ) -> list[AuditLog]:
        events = [e for e in self.db.audit_log.values() if e.account_id == account_id]
        if app_name is not None:
            events = [e for e in events if e.app_name == app_name]
        if env_name is not None:
            events = [e for e in events if e.env_name == env_name]
        # dict keeps insertion order; newest first like ORDER BY created_at DESC
        events.reverse()
        return events[:limit]

    def user_names(self, account_id: str) -> dict[str, str]:
        return {
            u.id: u.name for u in self.db.users.values() if u.account_id == account_id
        }
