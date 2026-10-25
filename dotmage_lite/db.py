"""In-memory replacement for the SQLite database + SQLAlchemy session.

Each "table" is a dict id -> entity object. There is no persistence: all
state lives in RAM for the lifetime of the process. The instance is created
at the edge (console, tests) and passed down explicitly.
"""

from __future__ import annotations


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
