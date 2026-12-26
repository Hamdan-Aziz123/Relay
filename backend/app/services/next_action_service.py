"""Next-action suggestions (Phase 10): "what should someone do with this lead now?"

Plain rules, checked in order; the first one that fits wins. The AI's own
suggestion (from the latest qualification) is only used when no rule fits,
and is labelled as an AI suggestion. Nothing here changes data: it only reads.

Rules (most urgent first):
1. possible duplicate        → check the duplicate
2. AI result needs review    → check the AI qualification
3. customer waiting on reply → reply to the customer
4. follow-up date has passed → follow up
5. nobody owns the lead      → assign an owner
6. never contacted           → make first contact
7. follow-up due in 24 hours → follow up today
8. quiet for 7+ days         → check in
9. AI suggestion             → shown as "AI suggests …"
Won, lost and archived leads get no suggestion.
"""

import uuid
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Conversation, Lead, LeadQualification
from app.schemas.leads import NextAction

QUIET_DAYS = 7
TONE_RANK = {"urgent": 0, "warning": 1, "info": 2, "ai": 3}


def _days(delta: timedelta) -> int:
    return max(int(delta.total_seconds() // 86400), 0)


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def suggest(
    lead: Lead,
    *,
    now: datetime,
    needs_reply: bool = False,
    ai_next_action: str | None = None,
) -> NextAction | None:
    if lead.archived_at is not None or lead.stage.kind != "open":
        return None
    if lead.possible_duplicate_of_id is not None:
        return NextAction(
            code="review_duplicate", label="Check the possible duplicate", tone="warning"
        )
    if lead.qualification_status == "needs_review":
        return NextAction(code="review_ai", label="Check the AI qualification", tone="warning")
    if needs_reply:
        return NextAction(code="reply", label="Reply to the customer", tone="urgent")
    follow_up = lead.next_follow_up_at
    if follow_up is not None and follow_up < now:
        late = _days(now - follow_up)
        label = "Follow-up overdue" + (f" by {_plural(late, 'day')}" if late else "")
        if lead.next_follow_up_note:
            label += f": {lead.next_follow_up_note[:60]}"
        return NextAction(code="follow_up_overdue", label=label, tone="urgent")
    if lead.owner_membership_id is None:
        return NextAction(code="assign", label="Assign an owner", tone="info")
    if lead.last_contacted_at is None:
        waiting = _days(now - lead.created_at)
        if waiting >= 1:
            return NextAction(
                code="first_contact",
                label=f"Make first contact · waiting {_plural(waiting, 'day')}",
                tone="urgent",
            )
        return NextAction(code="first_contact", label="Make first contact", tone="info")
    if follow_up is not None and follow_up < now + timedelta(hours=24):
        return NextAction(code="follow_up_due", label="Follow up today", tone="info")
    quiet = _days(now - lead.last_activity_at)
    if quiet >= QUIET_DAYS:
        return NextAction(
            code="check_in", label=f"Check in · quiet for {_plural(quiet, 'day')}", tone="info"
        )
    if ai_next_action:
        return NextAction(code="ai", label=ai_next_action[:160], tone="ai")
    return None


def for_leads(
    db: Session, leads: Iterable[Lead], now: datetime | None = None
) -> dict[uuid.UUID, NextAction | None]:
    """Suggestions for many leads with two extra queries (not one per lead)."""
    leads = list(leads)
    if not leads:
        return {}
    now = now or datetime.now(UTC)
    ids = [lead.id for lead in leads]
    waiting = set(
        db.scalars(
            select(Conversation.lead_id).where(
                Conversation.lead_id.in_(ids), Conversation.needs_response.is_(True)
            )
        )
    )
    ranked = (
        select(
            LeadQualification.lead_id,
            LeadQualification.next_action,
            func.row_number()
            .over(
                partition_by=LeadQualification.lead_id,
                order_by=LeadQualification.created_at.desc(),
            )
            .label("n"),
        )
        .where(LeadQualification.lead_id.in_(ids))
        .subquery()
    )
    latest = dict(
        db.execute(select(ranked.c.lead_id, ranked.c.next_action).where(ranked.c.n == 1)).all()
    )
    return {
        lead.id: suggest(
            lead, now=now, needs_reply=lead.id in waiting, ai_next_action=latest.get(lead.id)
        )
        for lead in leads
    }
