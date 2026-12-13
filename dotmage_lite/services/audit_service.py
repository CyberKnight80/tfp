"""Audit log business logic."""

from __future__ import annotations

from dotmage_lite.domain.views import event_to_dict, filter_events
from dotmage_lite.models import Actor
from dotmage_lite.repositories import AuditRepository


class AuditService:
    def __init__(self, audit: AuditRepository) -> None:
        self.audit = audit

    def list_events(
        self,
        actor: Actor,
        *,
        app_name: str | None = None,
        env_name: str | None = None,
        limit: int = 100,
    ) -> dict:
        events = filter_events(
            self.audit.filter(account_id=actor.account_id),
            app_name=app_name,
            env_name=env_name,
            limit=limit,
        )
        authors = self.audit.authors(actor.account_id)
        return {"events": [event_to_dict(e, authors) for e in events]}
