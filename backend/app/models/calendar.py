"""Calendar (Phase 7): settings, meetings, reminders, history.

Organization ── CalendarSettings       working hours, buffer, reminders
Lead ──< Meeting >── host (membership)  PostgreSQL refuses double bookings
            └──< MeetingReminder        24 h email to customer, 30 min in-app to host
            └──< MeetingHistory         created / rescheduled / cancelled ...
"""

import uuid
from datetime import datetime, time
from typing import Any

from sqlalchemy import Boolean, ForeignKey, Integer, Text, Time
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models._types import created_at_column, updated_at_column, uuid_pk
from app.models.crm import Lead
from app.models.identity import OrganizationMembership


def _org_fk(unique: bool = False) -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        unique=unique,
    )


class CalendarSettings(Base):
    __tablename__ = "calendar_settings"

    id: Mapped[uuid.UUID] = uuid_pk()
    organization_id: Mapped[uuid.UUID] = _org_fk(unique=True)
    work_days: Mapped[list[int]] = mapped_column(JSONB, nullable=False, default=list)
    work_start: Mapped[time] = mapped_column(Time, nullable=False, default=time(9, 0))
    work_end: Mapped[time] = mapped_column(Time, nullable=False, default=time(19, 0))
    buffer_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    default_duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    customer_reminder_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    host_reminder_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    send_customer_emails: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class Meeting(Base):
    __tablename__ = "meetings"

    id: Mapped[uuid.UUID] = uuid_pk()
    organization_id: Mapped[uuid.UUID] = _org_fk()
    lead_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("leads.id", ondelete="CASCADE")
    )
    host_membership_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organization_memberships.id", ondelete="CASCADE"),
        nullable=False,
    )
    created_by_membership_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organization_memberships.id", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    type: Mapped[str] = mapped_column(Text, nullable=False)
    location: Mapped[str | None] = mapped_column(Text)
    starts_at: Mapped[datetime] = mapped_column(nullable=False)
    ends_at: Mapped[datetime] = mapped_column(nullable=False)
    blocked_until: Mapped[datetime] = mapped_column(nullable=False)
    timezone: Mapped[str] = mapped_column(Text, nullable=False, default="Asia/Karachi")
    status: Mapped[str] = mapped_column(Text, nullable=False, default="confirmed")
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    outside_hours: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()

    lead: Mapped[Lead | None] = relationship(lazy="joined")
    host: Mapped[OrganizationMembership] = relationship(
        lazy="joined", foreign_keys=[host_membership_id]
    )


class MeetingReminder(Base):
    __tablename__ = "meeting_reminders"

    id: Mapped[uuid.UUID] = uuid_pk()
    organization_id: Mapped[uuid.UUID] = _org_fk()
    meeting_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)  # customer_email | host_in_app
    recipient: Mapped[str] = mapped_column(Text, nullable=False)
    send_at: Mapped[datetime] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending")
    sent_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = created_at_column()


class MeetingHistory(Base):
    __tablename__ = "meeting_history"

    id: Mapped[uuid.UUID] = uuid_pk()
    organization_id: Mapped[uuid.UUID] = _org_fk()
    meeting_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False
    )
    action: Mapped[str] = mapped_column(Text, nullable=False)
    actor_membership_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organization_memberships.id", ondelete="SET NULL")
    )
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = created_at_column()
