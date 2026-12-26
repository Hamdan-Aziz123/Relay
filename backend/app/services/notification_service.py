"""Bell menu, read state, preferences and the daily email digest (Phase 9)."""

import html
import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.context import MemberContext
from app.integrations.email.message import EmailMessage
from app.models import Notification, Organization, OrganizationMembership
from app.schemas.notifications import NotificationOut, NotificationPage, NotificationPrefs
from app.services import email_service
from app.services.event_service import CATEGORIES, category_of

TABS: dict[str, tuple[str, ...]] = {
    "approvals": tuple(t for t, c in CATEGORIES.items() if c == "approvals"),
    "failures": tuple(t for t, c in CATEGORIES.items() if c == "failures"),
}
DIGEST_HOUR = 9


def _mine(member: MemberContext):  # type: ignore[no-untyped-def]
    return (
        Notification.organization_id == member.organization.id,
        Notification.recipient_membership_id == member.membership.id,
    )


def unread_count(db: Session, member: MemberContext) -> int:
    return (
        db.scalar(select(func.count()).where(*_mine(member), Notification.read_at.is_(None))) or 0
    )


def _out(n: Notification) -> NotificationOut:
    return NotificationOut(
        id=n.id,
        type=n.type,
        category=category_of(n.type),
        title=n.title,
        body=n.body,
        link=n.link,
        read=n.read_at is not None,
        created_at=n.created_at,
    )


def list_notifications(
    db: Session, member: MemberContext, tab: str, unread_only: bool, limit: int
) -> NotificationPage:
    query = select(Notification).where(*_mine(member))
    if tab in TABS:
        query = query.where(Notification.type.in_(TABS[tab]))
    elif tab == "mentions":
        query = query.where(Notification.type.like("mention%"))
    if unread_only:
        query = query.where(Notification.read_at.is_(None))
    rows = db.scalars(query.order_by(Notification.created_at.desc()).limit(limit))
    return NotificationPage(items=[_out(n) for n in rows], unread_count=unread_count(db, member))


def mark_read(db: Session, member: MemberContext, notification_id: uuid.UUID) -> None:
    db.execute(
        update(Notification)
        .where(*_mine(member), Notification.id == notification_id, Notification.read_at.is_(None))
        .values(read_at=datetime.now(UTC))
    )
    db.commit()


def mark_all_read(db: Session, member: MemberContext) -> int:
    result = db.execute(
        update(Notification)
        .where(*_mine(member), Notification.read_at.is_(None))
        .values(read_at=datetime.now(UTC))
    )
    db.commit()
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


def get_prefs(member: MemberContext) -> NotificationPrefs:
    return NotificationPrefs.model_validate(member.membership.notification_prefs or {})


def set_prefs(db: Session, member: MemberContext, prefs: NotificationPrefs) -> NotificationPrefs:
    member.membership.notification_prefs = {
        "muted": sorted(set(prefs.muted)),
        "email_digest": prefs.email_digest,
    }
    db.commit()
    return get_prefs(member)


# ---------------------------------------------------------------- daily digest


def _digest_message(
    membership: OrganizationMembership, organization: Organization, items: list[Notification]
) -> EmailMessage:
    app_url = get_settings().app_base_url.rstrip("/")
    lines = "".join(
        f'<li style="margin:0 0 8px"><a href="{app_url}{n.link or "/dashboard"}" '
        f'style="color:#1d4ed8">{html.escape(n.title)}</a>'
        + (f' <span style="color:#475569">· {html.escape(n.body)}</span>' if n.body else "")
        + "</li>"
        for n in items
    )
    text = "\n".join(f"- {n.title}" + (f": {n.body}" if n.body else "") for n in items)
    return EmailMessage(
        to=membership.user.email,
        subject=f"Relay daily summary · {len(items)} update{'s' if len(items) != 1 else ''} "
        f"in {organization.name}",
        text=f"Unread updates in {organization.name}:\n\n{text}\n\nOpen Relay: {app_url}/dashboard",
        html=email_service._layout(
            f"Your Relay summary for {organization.name}",
            f"<p>Unread updates from the last 24 hours:</p><ul>{lines}</ul>"
            f"{email_service._button(f'{app_url}/dashboard', 'Open Relay')}"
            '<p style="color:#64748b;font-size:12px">Turn this email off in '
            "Settings → Profile → Notifications.</p>",
        ),
        kind="digest",
    )


def send_digests(db: Session, now: datetime | None = None) -> int:
    """Once a day after 09:00 (organization time): one email with unread updates.

    Run every 15 minutes by Celery Beat. `last_digest_at` makes it once per day,
    even if the job runs many times or late.
    """
    now = now or datetime.now(UTC)
    sent = 0
    memberships = db.scalars(
        select(OrganizationMembership).where(
            OrganizationMembership.status == "active",
            OrganizationMembership.notification_prefs["email_digest"].as_boolean().is_(True),
        )
    ).unique()
    for membership in memberships:
        organization = membership.organization
        local = now.astimezone(ZoneInfo(organization.timezone))
        if local.hour < DIGEST_HOUR:
            continue
        today_9 = local.replace(hour=DIGEST_HOUR, minute=0, second=0, microsecond=0)
        if membership.last_digest_at and membership.last_digest_at >= today_9:
            continue
        membership.last_digest_at = now
        items = list(
            db.scalars(
                select(Notification)
                .where(
                    Notification.recipient_membership_id == membership.id,
                    Notification.read_at.is_(None),
                    Notification.created_at >= now - timedelta(hours=24),
                )
                .order_by(Notification.created_at.desc())
                .limit(20)
            )
        )
        db.commit()
        if items:
            email_service.send_email(_digest_message(membership, organization, items))
            sent += 1
    return sent
