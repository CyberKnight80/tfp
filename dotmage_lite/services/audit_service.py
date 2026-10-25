"""Audit log business logic."""

from __future__ import annotations

from dotmage_lite.calculations import event_to_dict, filter_events
from dotmage_lite.models import Actor
from dotmage_lite.repositories import AuditRepository


class AuditService:
    def __init__(self, audit_repo: AuditRepository) -> None:
        self.audit_repo = audit_repo

    def list_events(
        self,
        actor: Actor,
        *,
        app_name: str | None = None,
        env_name: str | None = None,
        limit: int = 100,
    ) -> dict:
        events = filter_events(
            self.audit_repo.list_for_account(actor.account_id),
            app_name=app_name,
            env_name=env_name,
            limit=limit,
        )
        names = self.audit_repo.user_names(actor.account_id)
        return {"events": [event_to_dict(e, names) for e in events]}
