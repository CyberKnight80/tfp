"""Repositories (ported from src/core/db/repository/*.py).

The eight SQLAlchemy repositories differed only in the table and in a handful
of `get_by_x_and_y` / `list_by_x` queries. They are generalised into one
`Repository[T]` over an in-memory table with criteria-based `find` / `filter`
(both delegate to pure helpers in domain/query.py). Only the queries that are
genuinely special stay specialised: cascade deletes, the stale-revision join
and the single-account lookup.

Entities are immutable, so `save()` is the only way to change one: it swaps
the current value for a new one. Repositories are the single place where
state changes.
"""

from __future__ import annotations

from operator import attrgetter
from typing import Generic, TypeVar

from dotmage_lite.db import InMemoryDB
from dotmage_lite.domain.query import filter_where, find_where
from dotmage_lite.functional import index_by
from dotmage_lite.models import Account, App, AuditLog, Environment, Revision, User

T = TypeVar("T")


class Repository(Generic[T]):
    def __init__(self, table: dict[str, T]) -> None:
        self.table = table

    def get(self, entity_id: str | None) -> T | None:
        return self.table.get(entity_id) if entity_id is not None else None

    def find(self, **criteria) -> T | None:
        return find_where(self.table.values(), **criteria)

    def filter(self, *, order_by: str | None = None, **criteria) -> list[T]:
        return filter_where(self.table.values(), order_by=order_by, **criteria)

    def save(self, entity: T) -> T:
        """Insert a new entity or replace the current value of an existing one."""
        self.table[entity.id] = entity
        return entity

    def remove(self, entity: T) -> None:
        del self.table[entity.id]


class AccountRepository(Repository[Account]):
    def __init__(self, db: InMemoryDB) -> None:
        super().__init__(db.accounts)

    def get_account(self) -> Account | None:
        # Single-tenant server: there is at most one account.
        return next(iter(self.table.values()), None)


class EnvironmentRepository(Repository[Environment]):
    def __init__(self, db: InMemoryDB) -> None:
        super().__init__(db.environments)
        self.revisions = Repository[Revision](db.revisions)

    def remove(self, env: Environment) -> None:
        # cascade="all, delete-orphan": revisions go with their environment.
        for rev in self.revisions.filter(environment_id=env.id):
            self.revisions.remove(rev)
        super().remove(env)


class AppRepository(Repository[App]):
    def __init__(self, db: InMemoryDB) -> None:
        super().__init__(db.apps)
        self.envs = EnvironmentRepository(db)

    def remove(self, app: App) -> None:
        for env in self.envs.filter(app_id=app.id):
            self.envs.remove(env)
        super().remove(app)


class RevisionRepository(Repository[Revision]):
    def __init__(self, db: InMemoryDB) -> None:
        super().__init__(db.revisions)
        self.db = db

    def list_stale(self, account_id: str, new_gen: int) -> list[tuple[Revision, str, str]]:
        """Revisions encrypted with a key generation older than *new_gen*,
        joined with their environment and app names."""
        rows = []
        for rev in self.table.values():
            env = self.db.environments[rev.environment_id]
            app = self.db.apps[env.app_id]
            if app.account_id == account_id and rev.key_gen < new_gen:
                rows.append((rev, env.name, app.name))
        rows.sort(key=lambda row: (row[2], row[1], row[0].rev_number))
        return rows


class AuditRepository(Repository[AuditLog]):
    def __init__(self, db: InMemoryDB) -> None:
        super().__init__(db.audit_log)
        self.db = db

    def authors(self, account_id: str) -> dict[str, User]:
        users = filter_where(self.db.users.values(), account_id=account_id)
        return index_by(users, attrgetter("id"))
