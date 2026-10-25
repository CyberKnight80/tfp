"""In-memory replacement for the SQLite database + SQLAlchemy session.

Each "table" is a dict id -> entity object. There is no persistence: all
state lives in RAM for the lifetime of the process.
"""

from __future__ import annotations

from functools import lru_cache


class InMemoryDB:
    def __init__(self) -> None:
        self.accounts: dict = {}
        self.apps: dict = {}
        self.environments: dict = {}
        self.revisions: dict = {}
        self.devices: dict = {}
        self.audit_log: dict = {}
        self.users: dict = {}
        self.invitations: dict = {}

    def reset(self) -> None:
        self.__init__()


@lru_cache
def get_db() -> InMemoryDB:
    return InMemoryDB()
