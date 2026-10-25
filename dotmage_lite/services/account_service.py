"""Account bootstrap business logic."""

from __future__ import annotations

from datetime import datetime

from dotmage_lite.audit import AuditAction
from dotmage_lite.constructors import audit_event, new_account, new_user
from dotmage_lite.exceptions import AccountExistsError
from dotmage_lite.models import Actor
from dotmage_lite.repositories import AccountRepository, AuditRepository, UserRepository
from dotmage_lite.tokens import TokenGenerator, sha256_hash


class AccountService:
    def __init__(
        self,
        account_repo: AccountRepository,
        user_repo: UserRepository,
        audit_repo: AuditRepository,
        tokens: TokenGenerator,
    ) -> None:
        self.account_repo = account_repo
        self.user_repo = user_repo
        self.audit_repo = audit_repo
        self.tokens = tokens

    def init_account(self, owner_name: str, *, now: datetime) -> dict:
        """First start: create the vault and its owner, print the bootstrap secret."""
        if self.account_repo.get_account() is not None:
            raise AccountExistsError()

        bootstrap_secret = self.tokens.bootstrap()
        account = new_account(sha256_hash(bootstrap_secret), now=now)
        self.account_repo.create(account)

        owner = new_user(account.id, owner_name, "owner", now=now)
        self.user_repo.create(owner)

        self.audit_repo.add(audit_event(
            AuditAction.ACCOUNT_INIT, Actor(account.id, None, owner.id), now=now,
        ))
        return {
            "account_id": account.id,
            "owner": owner.name,
            "bootstrap_secret": bootstrap_secret,
        }
