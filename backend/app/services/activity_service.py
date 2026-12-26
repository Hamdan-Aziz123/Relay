"""The lead timeline ("Stage changed: New → Qualified", "Note added", ...).

Every entry also updates the lead's "Last activity" column shown in the leads
table, so the list doesn't need to look up the timeline.
"""

import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy.orm import Session

from app.models import Activity, Lead

ActorType = Literal["user", "system", "ai", "customer"]


def record(
    db: Session,
    lead: Lead,
    *,
    activity_type: str,
    summary: str,
    actor_type: ActorType = "user",
    actor_membership_id: uuid.UUID | None = None,
    details: dict[str, Any] | None = None,
    touch_lead: bool = True,
) -> Activity:
    activity = Activity(
        organization_id=lead.organization_id,
        lead_id=lead.id,
        actor_type=actor_type,
        actor_membership_id=actor_membership_id,
        type=activity_type,
        summary=summary[:300],
        details=details or {},
        created_at=datetime.now(UTC),
    )
    db.add(activity)
    if touch_lead:
        lead.last_activity_at = activity.created_at
        lead.last_activity_summary = summary[:120]
    return activity
