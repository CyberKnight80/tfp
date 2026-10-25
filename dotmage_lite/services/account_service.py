"""Account bootstrap business logic."""

from __future__ import annotations

from datetime import datetime, timezone

from dotmage_lite.audit import AuditAction
from dotmage_lite.db import InMemoryDB
from dotmage_lite.exceptions import AccountExistsError
from dotmage_lite.models import Account, User
from dotmage_lite.repositories import AccountRepository, AuditRepository, UserRepository
from dotmage_lite.tokens import generate_bootstrap_secret, sha256_hash


class AccountService:
    def __init__(
        self,
        account_repo: AccountRepository,
        user_repo: UserRepository,
        audit_repo: AuditRepository,
    ) -> None:
        self.account_repo = account_repo
        self.user_repo = user_repo
        self.audit_repo = audit_repo

    def init_account(self, owner_name: str = "owner") -> dict:
        """First start: create the vault and its owner, print the bootstrap secret."""
        if self.account_repo.get_account() is not None:
            raise AccountExistsError()

        bootstrap_secret = generate_bootstrap_secret()
        now = datetime.now(timezone.utc)
        account = Account(
            bootstrap_secret_hash=sha256_hash(bootstrap_secret),
            created_at=now,
        )
        self.account_repo.create(account)

        owner = User(account_id=account.id, name=owner_name, role="owner", created_at=now)
        self.user_repo.create(owner)

        self.audit_repo.log(
            AuditAction.ACCOUNT_INIT, account.id, None, created_at=now, user_id=owner.id,
        )
        return {
            "account_id": account.id,
            "owner": owner.name,
            "bootstrap_secret": bootstrap_secret,
        }


def get_account_service(db: InMemoryDB) -> AccountService:
    return AccountService(AccountRepository(db), UserRepository(db), AuditRepository(db))
