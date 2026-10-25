"""Account bootstrap business logic."""

from __future__ import annotations

from datetime import datetime

from dotmage_lite.audit import AuditAction
from dotmage_lite.constructors import audit_event, new_account, new_user
from dotmage_lite.exceptions import AccountExistsError
from dotmage_lite.models import Actor, User
from dotmage_lite.repositories import AccountRepository, AuditRepository, Repository
from dotmage_lite.tokens import TokenGenerator, sha256_hash


class AccountService:
    def __init__(
        self,
        accounts: AccountRepository,
        users: Repository[User],
        audit: AuditRepository,
        tokens: TokenGenerator,
    ) -> None:
        self.accounts = accounts
        self.users = users
        self.audit = audit
        self.tokens = tokens

    def init_account(self, owner_name: str, *, now: datetime) -> dict:
        """First start: create the vault and its owner, print the bootstrap secret."""
        if self.accounts.get_account() is not None:
            raise AccountExistsError()

        bootstrap_secret = self.tokens.bootstrap()
        account = self.accounts.save(new_account(sha256_hash(bootstrap_secret), now=now))
        owner = self.users.save(new_user(account.id, owner_name, "owner", now=now))

        self.audit.save(audit_event(
            AuditAction.ACCOUNT_INIT, Actor(account.id, None, owner.id), now=now,
        ))
        return {
            "account_id": account.id,
            "owner": owner.name,
            "bootstrap_secret": bootstrap_secret,
        }
