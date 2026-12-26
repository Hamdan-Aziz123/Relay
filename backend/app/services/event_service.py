"""Outbox events and in-app notifications.

Events ("lead.created", "inquiry.received", ...) are written in the same
transaction as the change they describe, so an event exists if and only if the
change was saved. Phase 5 adds the dispatcher that turns them into automation
runs; the full list is in the implementation plan, Part 6.8.

Notifications are shown in the bell menu from Phase 9; they are recorded now so
nothing is lost.
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import permissions_for
from app.models import Event, Notification, OrganizationMembership


def emit(db: Session, organization_id: uuid.UUID, event_type: str, payload: dict[str, Any]) -> None:
    db.add(Event(organization_id=organization_id, type=event_type, payload=payload))


def notify(
    db: Session,
    *,
    organization_id: uuid.UUID,
    recipient_membership_id: uuid.UUID,
    notification_type: str,
    title: str,
    body: str | None = None,
    link: str | None = None,
) -> None:
    db.add(
        Notification(
            organization_id=organization_id,
            recipient_membership_id=recipient_membership_id,
            type=notification_type,
            title=title,
            body=body,
            link=link,
        )
    )


def notify_permission_holders(
    db: Session,
    *,
    organization_id: uuid.UUID,
    permission: str,
    notification_type: str,
    title: str,
    body: str | None = None,
    link: str | None = None,
    exclude_membership_id: uuid.UUID | None = None,
) -> None:
    """Notify every active member whose role has `permission` with scope "all"."""
    members = db.scalars(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.status == "active",
        )
    ).unique()
    for member in members:
        if member.id == exclude_membership_id:
            continue
        if permissions_for(member.role.key).get(permission) == "all":
            notify(
                db,
                organization_id=organization_id,
                recipient_membership_id=member.id,
                notification_type=notification_type,
                title=title,
                body=body,
                link=link,
            )
