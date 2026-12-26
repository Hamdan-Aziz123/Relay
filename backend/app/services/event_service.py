"""Outbox events and in-app notifications.

Events ("lead.created", "inquiry.received", ...) are written in the same
transaction as the change they describe, so an event exists if and only if the
change was saved. The dispatcher (ai_task_service.dispatch_events) turns them
into work: AI qualification and automation runs (Phase 8). The full list is
in the implementation plan, Part 6.8.

Notifications are shown in the bell menu (Phase 9). Each person can mute
categories in Profile → Notifications; muted notifications are not created.
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import run_after_commit
from app.core.permissions import permissions_for_role
from app.models import Event, Notification, OrganizationMembership
from app.workers import queue

# Events that should be handled right away instead of waiting for the next
# 5-second dispatcher run (a new lead should start AI qualification at once).
IMMEDIATE_EVENTS = frozenset({"lead.created"})


def emit(db: Session, organization_id: uuid.UUID, event_type: str, payload: dict[str, Any]) -> None:
    origin = db.info.get("workflow_origin")
    if origin:
        # Written by a workflow step: remember which one, so it can't trigger itself (Phase 8).
        payload = {**payload, "_origin": origin}
    db.add(Event(organization_id=organization_id, type=event_type, payload=payload))
    if event_type in IMMEDIATE_EVENTS and not db.info.get("dispatch_queued"):
        db.info["dispatch_queued"] = True

        def _send() -> None:
            db.info.pop("dispatch_queued", None)
            queue.enqueue_event_dispatch()

        run_after_commit(db, _send)


# Notification type → category (Profile preferences and the bell menu tabs).
CATEGORIES: dict[str, str] = {
    "draft.submitted": "approvals",
    "draft.rejected": "approvals",
    "workflow.approval": "approvals",
    "workflow.approval_overdue": "approvals",
    "email.failed": "failures",
    "workflow.run_failed": "failures",
    "import.failed": "failures",
    "import.finished": "leads",
    "lead.assigned": "assignments",
    "lead.inquiry_received": "leads",
    "lead.needs_review": "leads",
    "lead.possible_duplicate": "leads",
    "message.received": "leads",
    "email.sent": "leads",
    "meeting.scheduled": "meetings",
    "meeting.reminder": "meetings",
    "workflow.notify": "automation",
}
MUTABLE_CATEGORIES = ("assignments", "leads", "meetings", "automation", "approvals", "failures")


def category_of(notification_type: str) -> str:
    if notification_type.startswith("mention"):
        return "mentions"
    return CATEGORIES.get(notification_type, "other")


def is_muted(member: OrganizationMembership | None, notification_type: str) -> bool:
    muted = (member.notification_prefs or {}).get("muted", []) if member else []
    return category_of(notification_type) in muted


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
    if is_muted(db.get(OrganizationMembership, recipient_membership_id), notification_type):
        return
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
        if permissions_for_role(member.role).get(permission) == "all":
            notify(
                db,
                organization_id=organization_id,
                recipient_membership_id=member.id,
                notification_type=notification_type,
                title=title,
                body=body,
                link=link,
            )
