"""Audit log business logic."""

from __future__ import annotations

from dotmage_lite.domain.views import audit_feed
from dotmage_lite.models import Actor, User
from dotmage_lite.repositories import AuditRepository, Repository


class AuditService:
    def __init__(self, audit: AuditRepository, users: Repository[User]) -> None:
        self.audit = audit
        self.users = users

    def list_events(
        self,
        actor: Actor,
        *,
        app_name: str | None = None,
        env_name: str | None = None,
        limit: int = 100,
    ) -> dict:
        events = self.audit.filter(account_id=actor.account_id)
        users = self.users.filter(account_id=actor.account_id)
        feed = audit_feed(events, users, app_name=app_name, env_name=env_name, limit=limit)
        return {"events": feed}
