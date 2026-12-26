"""Meetings: scheduling rules, availability, reminders (Calendar and Meeting boards).

Two layers stop double bookings:
1. Here, before saving: a friendly message naming the clash and a suggested time.
2. In PostgreSQL: an exclusion constraint refuses overlapping meetings for the
   same host even if two people click "Schedule" at the same moment.

All "working hours" and "which day" logic uses the organization's time zone
(Asia/Karachi by default). Times are stored in UTC.
"""

import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, NoReturn
from zoneinfo import ZoneInfo

from sqlalchemy import Select, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.context import MemberContext
from app.core.database import run_after_commit
from app.core.errors import AppError
from app.core.tenancy import system_context
from app.integrations.calendar.base import PROVIDERS
from app.integrations.calendar.ics import IcsEvent, build_calendar
from app.models import (
    CalendarSettings,
    Lead,
    Meeting,
    MeetingHistory,
    MeetingReminder,
    Organization,
    OrganizationMembership,
)
from app.schemas.calendar import (
    Availability,
    BusyBlock,
    CalendarProviderOut,
    CalendarSettingsOut,
    CalendarSettingsUpdate,
    FreeSlot,
    HistoryOut,
    MeetingCreate,
    MeetingDetail,
    MeetingLead,
    MeetingOut,
    MeetingUpdate,
    ReminderOut,
)
from app.services import activity_service, audit_service, email_service, event_service
from app.services.lead_service import _member_ref, get_lead

ACTIVE = ("pending", "confirmed", "rescheduled", "completed")
TYPE_LABELS = {
    "site_visit": "Site visit",
    "call": "Call",
    "proposal": "Proposal meeting",
    "internal": "Internal meeting",
}
SLOT_STEP = timedelta(minutes=30)
PAST_GRACE = timedelta(minutes=5)


def _now() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------- settings


def get_settings_row(db: Session, organization_id: uuid.UUID) -> CalendarSettings:
    row = db.scalar(
        select(CalendarSettings).where(CalendarSettings.organization_id == organization_id)
    )
    if row is None:
        # INSERT ... ON CONFLICT DO NOTHING: two first requests at once don't clash.
        db.execute(
            pg_insert(CalendarSettings)
            .values(organization_id=organization_id, work_days=[1, 2, 3, 4, 5, 6])
            .on_conflict_do_nothing(index_elements=["organization_id"])
        )
        row = db.scalars(
            select(CalendarSettings).where(CalendarSettings.organization_id == organization_id)
        ).one()
    return row


def settings_out(row: CalendarSettings, organization: Organization) -> CalendarSettingsOut:
    return CalendarSettingsOut(
        timezone=organization.timezone,
        work_days=list(row.work_days),
        work_start=row.work_start,
        work_end=row.work_end,
        buffer_minutes=row.buffer_minutes,
        default_duration_minutes=row.default_duration_minutes,
        customer_reminder_hours=row.customer_reminder_hours,
        host_reminder_minutes=row.host_reminder_minutes,
        send_customer_emails=row.send_customer_emails,
        providers=[CalendarProviderOut(key=p.key, name=p.name, status=p.status) for p in PROVIDERS],
    )


def update_settings(
    db: Session, member: MemberContext, body: CalendarSettingsUpdate
) -> CalendarSettings:
    row = get_settings_row(db, member.organization.id)
    data = body.model_dump(exclude_unset=True)
    start = data.get("work_start", row.work_start)
    end = data.get("work_end", row.work_end)
    if end <= start:
        raise AppError(
            "VALIDATION_ERROR",
            "Some fields are invalid.",
            422,
            fields={"work_end": "Working hours must end after they start."},
        )
    for key, value in data.items():
        setattr(row, key, value)
    audit_service.record(
        db,
        organization_id=member.organization.id,
        actor_user_id=member.user.id,
        action="calendar.settings_updated",
        entity_type="calendar_settings",
        entity_id=row.id,
        details={"fields": sorted(data)},
    )
    db.commit()
    return row


# ---------------------------------------------------------------- reading


def _sees_all(member: MemberContext) -> bool:
    return member.scope("meetings.manage") == "all"


def _visible(query: Select[Any], member: MemberContext) -> Select[Any]:
    query = query.where(Meeting.organization_id == member.organization.id)
    if not _sees_all(member):
        mine = member.membership.id
        query = query.outerjoin(Lead, Lead.id == Meeting.lead_id).where(
            or_(Meeting.host_membership_id == mine, Lead.owner_membership_id == mine)
        )
    return query


def _require_access(member: MemberContext) -> None:
    if member.scope("meetings.manage") is None:
        raise AppError("PERMISSION_DENIED", "You don't have permission to do this.", 403)


def get_meeting(db: Session, member: MemberContext, meeting_id: uuid.UUID) -> Meeting:
    _require_access(member)
    meeting = db.scalar(_visible(select(Meeting), member).where(Meeting.id == meeting_id))
    if meeting is None:
        raise AppError("MEETING_NOT_FOUND", "Meeting not found.", 404)
    return meeting


def _can_edit(member: MemberContext, meeting: Meeting) -> bool:
    if _sees_all(member):
        return True
    mine = member.membership.id
    return meeting.host_membership_id == mine or (
        meeting.lead is not None and meeting.lead.owner_membership_id == mine
    )


def meeting_out(member: MemberContext, meeting: Meeting) -> MeetingOut:
    lead = meeting.lead
    host = _member_ref(meeting.host)
    assert host is not None  # noqa: S101 - host is required
    return MeetingOut(
        id=meeting.id,
        title=meeting.title,
        type=meeting.type,  # type: ignore[arg-type]
        status=meeting.status,  # type: ignore[arg-type]
        starts_at=meeting.starts_at,
        ends_at=meeting.ends_at,
        timezone=meeting.timezone,
        location=meeting.location,
        description=meeting.description,
        lead=MeetingLead(id=lead.id, full_name=lead.full_name, email=lead.email, phone=lead.phone)
        if lead
        else None,
        host=host,
        cancel_reason=meeting.cancel_reason,
        outside_hours=meeting.outside_hours,
        sequence=meeting.sequence,
        can_edit=_can_edit(member, meeting),
        created_at=meeting.created_at,
        updated_at=meeting.updated_at,
    )


def meeting_detail(db: Session, member: MemberContext, meeting: Meeting) -> MeetingDetail:
    reminders = list(
        db.scalars(
            select(MeetingReminder)
            .where(MeetingReminder.meeting_id == meeting.id)
            .order_by(MeetingReminder.send_at)
        )
    )
    history = list(
        db.scalars(
            select(MeetingHistory)
            .where(MeetingHistory.meeting_id == meeting.id)
            .order_by(MeetingHistory.created_at)
        )
    )
    actor_ids = {h.actor_membership_id for h in history if h.actor_membership_id}
    actors = (
        {
            m.id: m
            for m in db.scalars(
                select(OrganizationMembership).where(OrganizationMembership.id.in_(actor_ids))
            )
        }
        if actor_ids
        else {}
    )
    base = meeting_out(member, meeting)
    return MeetingDetail(
        **base.model_dump(),
        reminders=[
            ReminderOut(
                kind=r.kind,  # type: ignore[arg-type]
                send_at=r.send_at,
                status=r.status,
                sent_at=r.sent_at,
            )
            for r in reminders
            if r.status != "cancelled"
        ],
        history=[
            HistoryOut(
                action=h.action,
                actor=_member_ref(actors.get(h.actor_membership_id))
                if h.actor_membership_id
                else None,
                details=h.details,
                created_at=h.created_at,
            )
            for h in history
        ],
    )


def list_meetings(
    db: Session,
    member: MemberContext,
    *,
    start: datetime,
    end: datetime,
    host_id: uuid.UUID | None,
    meeting_type: str | None,
    status: str | None,
    lead_id: uuid.UUID | None,
) -> list[MeetingOut]:
    _require_access(member)
    if end <= start or end - start > timedelta(days=100):
        raise AppError("VALIDATION_ERROR", "Choose a range of up to 100 days.", 422)
    query = _visible(select(Meeting), member).where(
        Meeting.starts_at < end, Meeting.ends_at > start
    )
    if host_id:
        query = query.where(Meeting.host_membership_id == host_id)
    if meeting_type:
        query = query.where(Meeting.type == meeting_type)
    if status:
        query = query.where(Meeting.status == status)
    else:
        query = query.where(Meeting.status != "cancelled")
    if lead_id:
        query = query.where(Meeting.lead_id == lead_id)
    rows = db.scalars(query.order_by(Meeting.starts_at).limit(1000)).unique()
    return [meeting_out(member, m) for m in rows]


# ---------------------------------------------------------------- time helpers


def _tz(organization: Organization) -> ZoneInfo:
    try:
        return ZoneInfo(organization.timezone)
    except Exception:  # an unknown name: fall back rather than crash
        return ZoneInfo("Asia/Karachi")


def when_text(moment: datetime, tz: ZoneInfo) -> str:
    local = moment.astimezone(tz)
    hour = local.strftime("%I:%M %p").lstrip("0")
    day = f"{local.strftime('%A')}, {local.day} {local.strftime('%B %Y')}"
    return f"{day} at {hour} ({local.tzname()})"


def _day_window(day: date, row: CalendarSettings, tz: ZoneInfo) -> tuple[datetime, datetime] | None:
    if day.isoweekday() not in row.work_days:
        return None
    return (
        datetime.combine(day, row.work_start, tzinfo=tz),
        datetime.combine(day, row.work_end, tzinfo=tz),
    )


def _within_hours(start: datetime, end: datetime, row: CalendarSettings, tz: ZoneInfo) -> bool:
    window = _day_window(start.astimezone(tz).date(), row, tz)
    return window is not None and start >= window[0] and end <= window[1]


def _busy(
    db: Session,
    host_id: uuid.UUID,
    start: datetime,
    end: datetime,
    exclude_id: uuid.UUID | None = None,
) -> list[Meeting]:
    query = select(Meeting).where(
        Meeting.host_membership_id == host_id,
        Meeting.status != "cancelled",
        Meeting.starts_at < end,
        Meeting.blocked_until > start,
    )
    if exclude_id:
        query = query.where(Meeting.id != exclude_id)
    return list(db.scalars(query.order_by(Meeting.starts_at)).unique())


def suggest_slot(
    db: Session,
    organization: Organization,
    row: CalendarSettings,
    host_id: uuid.UUID,
    after: datetime,
    duration: timedelta,
    exclude_id: uuid.UUID | None = None,
) -> datetime | None:
    """The nearest free start time at or after `after`, within working hours (14 days)."""
    tz = _tz(organization)
    buffer = timedelta(minutes=row.buffer_minutes)
    earliest = max(after, _now() + PAST_GRACE)
    for offset in range(15):
        day = earliest.astimezone(tz).date() + timedelta(days=offset)
        window = _day_window(day, row, tz)
        if window is None:
            continue
        candidate = window[0]
        while candidate < earliest:
            candidate += SLOT_STEP
        busy = _busy(db, host_id, window[0], window[1] + buffer, exclude_id)
        while candidate + duration <= window[1]:
            blocked = candidate + duration + buffer
            if all(not (m.starts_at < blocked and m.blocked_until > candidate) for m in busy):
                return candidate
            candidate += SLOT_STEP
    return None


def availability(
    db: Session,
    member: MemberContext,
    host_id: uuid.UUID | None,
    day: date,
    duration_minutes: int | None,
) -> Availability:
    _require_access(member)
    host = _host(db, member, host_id)
    row = get_settings_row(db, member.organization.id)
    tz = _tz(member.organization)
    duration = timedelta(minutes=duration_minutes or row.default_duration_minutes)
    buffer = timedelta(minutes=row.buffer_minutes)
    window = _day_window(day, row, tz)
    day_start = datetime.combine(day, time(0, 0), tzinfo=tz)
    busy = _busy(db, host.id, day_start, day_start + timedelta(days=1))
    visible: set[uuid.UUID] = set()
    if busy:
        visible = set(
            db.scalars(
                _visible(select(Meeting.id), member).where(Meeting.id.in_([b.id for b in busy]))
            )
        )
    free: list[FreeSlot] = []
    if window is not None:
        candidate = window[0]
        earliest = _now() + PAST_GRACE
        while candidate + duration <= window[1]:
            blocked = candidate + duration + buffer
            clash = any(m.starts_at < blocked and m.blocked_until > candidate for m in busy)
            if candidate >= earliest and not clash:
                free.append(FreeSlot(starts_at=candidate, ends_at=candidate + duration))
            candidate += SLOT_STEP
    ref = _member_ref(host)
    assert ref is not None  # noqa: S101
    db.commit()
    return Availability(
        host=ref,
        date=day,
        timezone=str(tz),
        working=window is not None,
        work_start=window[0] if window else None,
        work_end=window[1] if window else None,
        busy=[
            BusyBlock(
                starts_at=m.starts_at,
                ends_at=m.blocked_until,
                title=m.title if m.id in visible else None,
            )
            for m in busy
        ],
        free=free,
    )


# ---------------------------------------------------------------- writing


def _host(db: Session, member: MemberContext, host_id: uuid.UUID | None) -> OrganizationMembership:
    if host_id is None or host_id == member.membership.id:
        return member.membership
    if not _sees_all(member):
        raise AppError(
            "PERMISSION_DENIED", "You can only schedule meetings in your own calendar.", 403
        )
    host = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.id == host_id,
            OrganizationMembership.organization_id == member.organization.id,
            OrganizationMembership.status == "active",
        )
    )
    if host is None:
        raise AppError("MEMBER_NOT_FOUND", "That team member wasn't found.", 404)
    return host


def _validate_times(
    db: Session,
    member: MemberContext,
    row: CalendarSettings,
    host: OrganizationMembership,
    start: datetime,
    end: datetime,
    allow_outside_hours: bool,
    exclude_id: uuid.UUID | None = None,
) -> bool:
    """Checks the rules; returns True when the meeting is outside working hours (allowed)."""
    tz = _tz(member.organization)
    if end <= start:
        raise AppError(
            "VALIDATION_ERROR",
            "Some fields are invalid.",
            422,
            fields={"ends_at": "End after start."},
        )
    if end - start > timedelta(hours=12):
        raise AppError("VALIDATION_ERROR", "A meeting can be at most 12 hours long.", 422)
    if start < _now() - PAST_GRACE:
        raise AppError("MEETING_IN_PAST", "That time has already passed. Pick a future time.", 422)
    outside = not _within_hours(start, end, row, tz)
    if outside and not allow_outside_hours:
        raise AppError(
            "OUTSIDE_WORKING_HOURS",
            f"That's outside working hours ({row.work_start.strftime('%H:%M')} to "
            f"{row.work_end.strftime('%H:%M')}, {_days_text(row.work_days)}).",
            422,
        )
    if outside and not _sees_all(member):
        raise AppError(
            "PERMISSION_DENIED", "Only managers can book meetings outside working hours.", 403
        )
    buffer = timedelta(minutes=row.buffer_minutes)
    clashes = _busy(db, host.id, start, end + buffer, exclude_id)
    if clashes:
        _raise_conflict(db, member, row, host, clashes[0], start, end, exclude_id)
    return outside


_DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _days_text(days: list[int]) -> str:
    return ", ".join(_DAY_NAMES[d - 1] for d in sorted(days))


def _raise_conflict(
    db: Session,
    member: MemberContext,
    row: CalendarSettings,
    host: OrganizationMembership,
    clash: Meeting | None,
    start: datetime,
    end: datetime,
    exclude_id: uuid.UUID | None,
) -> NoReturn:
    tz = _tz(member.organization)
    suggestion = suggest_slot(db, member.organization, row, host.id, start, end - start, exclude_id)
    clash_text = (
        f"{host.user.full_name} already has a meeting from "
        f"{clash.starts_at.astimezone(tz).strftime('%I:%M %p').lstrip('0')} to "
        f"{clash.ends_at.astimezone(tz).strftime('%I:%M %p').lstrip('0')}"
        if clash
        else f"{host.user.full_name} is already booked then"
    )
    buffer_text = f" (plus a {row.buffer_minutes}-minute buffer)" if row.buffer_minutes else ""
    fields = {"suggested_start": suggestion.isoformat()} if suggestion else None
    raise AppError(
        "MEETING_CONFLICT",
        f"{clash_text}{buffer_text}."
        + (
            f" Next free time: {suggestion.astimezone(tz).strftime('%a %d %b, %I:%M %p')}."
            if suggestion
            else ""
        ),
        409,
        fields=fields,
    )


def _history(
    db: Session, meeting: Meeting, action: str, member: MemberContext | None, **details: Any
) -> None:
    db.add(
        MeetingHistory(
            organization_id=meeting.organization_id,
            meeting_id=meeting.id,
            action=action,
            actor_membership_id=member.membership.id if member else None,
            details=details,
            created_at=_now(),
        )
    )


def _schedule_reminders(db: Session, meeting: Meeting, row: CalendarSettings) -> None:
    for reminder in db.scalars(
        select(MeetingReminder).where(
            MeetingReminder.meeting_id == meeting.id, MeetingReminder.status == "pending"
        )
    ):
        reminder.status = "cancelled"
    now = _now()
    lead = meeting.lead
    if (
        row.send_customer_emails
        and row.customer_reminder_hours
        and lead is not None
        and lead.email
        and meeting.type != "internal"
    ):
        send_at = meeting.starts_at - timedelta(hours=row.customer_reminder_hours)
        if send_at > now:
            db.add(
                MeetingReminder(
                    organization_id=meeting.organization_id,
                    meeting_id=meeting.id,
                    kind="customer_email",
                    recipient=lead.email,
                    send_at=send_at,
                )
            )
    if row.host_reminder_minutes:
        send_at = meeting.starts_at - timedelta(minutes=row.host_reminder_minutes)
        if send_at > now:
            db.add(
                MeetingReminder(
                    organization_id=meeting.organization_id,
                    meeting_id=meeting.id,
                    kind="host_in_app",
                    recipient=str(meeting.host_membership_id),
                    send_at=send_at,
                )
            )


def _customer_email(
    db: Session, meeting: Meeting, row: CalendarSettings, kind: str, reason: str | None = None
) -> None:
    lead = meeting.lead
    if not row.send_customer_emails or lead is None or not lead.email or meeting.type == "internal":
        return
    organization = db.get(Organization, meeting.organization_id)
    assert organization is not None  # noqa: S101
    message = email_service.meeting_email(
        kind=kind,
        to=lead.email,
        customer_name=lead.first_name,
        organization_name=organization.name,
        title=meeting.title,
        what=TYPE_LABELS.get(meeting.type, "meeting").lower(),
        when_text=when_text(meeting.starts_at, _tz(organization)),
        location=meeting.location,
        host_name=meeting.host.user.full_name,
        reason=reason,
    )
    run_after_commit(db, lambda: email_service.send_email(message))


def _lead_activity(
    db: Session, meeting: Meeting, member: MemberContext, verb: str, **details: Any
) -> None:
    if meeting.lead is None:
        return
    tz = _tz(member.organization)
    local = meeting.starts_at.astimezone(tz)
    label = TYPE_LABELS.get(meeting.type, "Meeting")
    activity_service.record(
        db,
        meeting.lead,
        activity_type=f"meeting_{verb}",
        summary=f"{label} {verb} · {local.strftime('%a %d %b, %I:%M %p')}",
        actor_membership_id=member.membership.id,
        details={"meeting_id": str(meeting.id), **details},
    )


def _save(db: Session, member: MemberContext, row: CalendarSettings, meeting: Meeting) -> None:
    """Flush, turning the database's double-booking refusal into a friendly 409."""
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        if "meetings_no_double_booking" not in str(exc.orig):
            raise
        host = db.get(OrganizationMembership, meeting.host_membership_id)
        assert host is not None  # noqa: S101
        _raise_conflict(db, member, row, host, None, meeting.starts_at, meeting.ends_at, meeting.id)


def create(db: Session, member: MemberContext, body: MeetingCreate) -> Meeting:
    _require_access(member)
    row = get_settings_row(db, member.organization.id)
    host = _host(db, member, body.host_membership_id)
    lead: Lead | None = None
    if body.lead_id is not None:
        lead = get_lead(db, member, body.lead_id)
        if not _sees_all(member) and lead.owner_membership_id != member.membership.id:
            raise AppError("PERMISSION_DENIED", "You can only book meetings for your leads.", 403)
    start, end = body.starts_at.astimezone(UTC), body.ends_at.astimezone(UTC)
    outside = _validate_times(db, member, row, host, start, end, body.allow_outside_hours)
    meeting = Meeting(
        organization_id=member.organization.id,
        lead_id=lead.id if lead else None,
        host_membership_id=host.id,
        created_by_membership_id=member.membership.id,
        title=body.title,
        description=body.description or None,
        type=body.type,
        location=body.location or None,
        starts_at=start,
        ends_at=end,
        blocked_until=end + timedelta(minutes=row.buffer_minutes),
        timezone=member.organization.timezone,
        status="pending" if body.needs_confirmation else "confirmed",
        outside_hours=outside,
    )
    meeting.lead = lead
    meeting.host = host
    db.add(meeting)
    _save(db, member, row, meeting)
    _history(db, meeting, "created", member, starts_at=start.isoformat(), status=meeting.status)
    _schedule_reminders(db, meeting, row)
    _lead_activity(db, meeting, member, "scheduled")
    event_service.emit(
        db,
        meeting.organization_id,
        "meeting.scheduled",
        {
            "meeting_id": str(meeting.id),
            "lead_id": str(lead.id) if lead else None,
            "type": meeting.type,
        },
    )
    if host.id != member.membership.id:
        event_service.notify(
            db,
            organization_id=meeting.organization_id,
            recipient_membership_id=host.id,
            notification_type="meeting.scheduled",
            title=f"New meeting: {meeting.title}",
            body=when_text(start, _tz(member.organization)),
            link=f"/calendar?meeting={meeting.id}",
        )
    _customer_email(db, meeting, row, "confirmation")
    db.commit()
    return meeting


def update(
    db: Session, member: MemberContext, meeting_id: uuid.UUID, body: MeetingUpdate
) -> Meeting:
    meeting = get_meeting(db, member, meeting_id)
    if not _can_edit(member, meeting):
        raise AppError("PERMISSION_DENIED", "You can't change this meeting.", 403)
    if meeting.status == "cancelled":
        raise AppError("MEETING_CANCELLED", "This meeting was cancelled. Schedule a new one.", 409)
    if body.sequence != meeting.sequence:
        raise AppError(
            "VERSION_CONFLICT", "This meeting changed since you opened it. Reload it.", 409
        )
    row = get_settings_row(db, member.organization.id)
    changes: dict[str, Any] = {}
    for field in ("title", "type", "location", "description"):
        value = getattr(body, field)
        if value is not None and value != getattr(meeting, field):
            changes[field] = value
            optional = field in ("location", "description")
            setattr(meeting, field, (value or None) if optional else value)

    new_host = meeting.host
    if body.host_membership_id and body.host_membership_id != meeting.host_membership_id:
        new_host = _host(db, member, body.host_membership_id)
    start = body.starts_at.astimezone(UTC) if body.starts_at else meeting.starts_at
    end = body.ends_at.astimezone(UTC) if body.ends_at else meeting.ends_at
    if body.starts_at and not body.ends_at:
        end = start + (meeting.ends_at - meeting.starts_at)  # keep the length
    moved = (
        start != meeting.starts_at
        or end != meeting.ends_at
        or new_host.id != meeting.host_membership_id
    )
    if moved:
        outside = _validate_times(
            db, member, row, new_host, start, end, body.allow_outside_hours, meeting.id
        )
        changes["from"] = meeting.starts_at.isoformat()
        changes["to"] = start.isoformat()
        meeting.starts_at, meeting.ends_at = start, end
        meeting.blocked_until = end + timedelta(minutes=row.buffer_minutes)
        meeting.host_membership_id = new_host.id
        meeting.host = new_host
        meeting.outside_hours = outside
        meeting.status = "rescheduled"
    if body.status and body.status != meeting.status and not moved:
        if body.status == "completed" and meeting.starts_at > _now():
            raise AppError(
                "MEETING_NOT_STARTED", "A meeting can be completed once it has started.", 409
            )
        changes["status"] = body.status
        meeting.status = body.status
    if not changes:
        return meeting
    meeting.sequence += 1
    _save(db, member, row, meeting)
    action = (
        "rescheduled" if moved else (body.status or "edited") if "status" in changes else "edited"
    )
    _history(db, meeting, action, member, **{k: str(v) for k, v in changes.items()})
    if moved:
        _schedule_reminders(db, meeting, row)
        _lead_activity(db, meeting, member, "rescheduled")
        event_service.emit(
            db, meeting.organization_id, "meeting.rescheduled", {"meeting_id": str(meeting.id)}
        )
        _customer_email(db, meeting, row, "rescheduled")
    elif "status" in changes and body.status == "completed":
        _lead_activity(db, meeting, member, "completed")
    db.commit()
    return meeting


def cancel(db: Session, member: MemberContext, meeting_id: uuid.UUID, reason: str) -> Meeting:
    meeting = get_meeting(db, member, meeting_id)
    if not _can_edit(member, meeting):
        raise AppError("PERMISSION_DENIED", "You can't change this meeting.", 403)
    if meeting.status in ("cancelled", "completed"):
        raise AppError("MEETING_CLOSED", f"This meeting is already {meeting.status}.", 409)
    row = get_settings_row(db, member.organization.id)
    meeting.status = "cancelled"
    meeting.cancel_reason = reason
    meeting.sequence += 1
    for reminder in db.scalars(
        select(MeetingReminder).where(
            MeetingReminder.meeting_id == meeting.id, MeetingReminder.status == "pending"
        )
    ):
        reminder.status = "cancelled"
    _history(db, meeting, "cancelled", member, reason=reason)
    _lead_activity(db, meeting, member, "cancelled", reason=reason)
    event_service.emit(
        db, meeting.organization_id, "meeting.cancelled", {"meeting_id": str(meeting.id)}
    )
    if meeting.starts_at > _now():
        _customer_email(db, meeting, row, "cancelled", reason=None)
    db.commit()
    return meeting


# ---------------------------------------------------------------- reminders (worker)


def send_due_reminders(db: Session, limit: int = 100) -> int:
    """Celery Beat runs this every minute. Each reminder is sent once: its row is
    locked and marked "sent" in the same transaction; emails go out after commit."""
    now = _now()
    sent = 0
    with system_context(db):
        due = list(
            db.scalars(
                select(MeetingReminder)
                .where(MeetingReminder.status == "pending", MeetingReminder.send_at <= now)
                .order_by(MeetingReminder.send_at)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        )
        for reminder in due:
            meeting = db.get(Meeting, reminder.meeting_id)
            if meeting is None or meeting.status == "cancelled" or meeting.ends_at < now:
                reminder.status = "cancelled"
                continue
            organization = db.get(Organization, meeting.organization_id)
            assert organization is not None  # noqa: S101
            tz = _tz(organization)
            if reminder.kind == "customer_email" and meeting.lead is not None:
                message = email_service.meeting_email(
                    kind="reminder",
                    to=reminder.recipient,
                    customer_name=meeting.lead.first_name,
                    organization_name=organization.name,
                    title=meeting.title,
                    what=TYPE_LABELS.get(meeting.type, "meeting").lower(),
                    when_text=when_text(meeting.starts_at, tz),
                    location=meeting.location,
                    host_name=meeting.host.user.full_name,
                )
                run_after_commit(db, lambda message=message: email_service.send_email(message))
            elif reminder.kind == "host_in_app":
                event_service.notify(
                    db,
                    organization_id=meeting.organization_id,
                    recipient_membership_id=meeting.host_membership_id,
                    notification_type="meeting.reminder",
                    title=f"Soon: {meeting.title}",
                    body=when_text(meeting.starts_at, tz),
                    link=f"/calendar?meeting={meeting.id}",
                )
            reminder.status = "sent"
            reminder.sent_at = now
            sent += 1
        db.commit()
    return sent


# ---------------------------------------------------------------- .ics


def _ics_event(meeting: Meeting) -> IcsEvent:
    status = {"cancelled": "CANCELLED", "pending": "TENTATIVE"}.get(meeting.status, "CONFIRMED")
    with_lead = f" with {meeting.lead.full_name}" if meeting.lead else ""
    return IcsEvent(
        uid=f"{meeting.id}@relay.local",
        starts_at=meeting.starts_at,
        ends_at=meeting.ends_at,
        summary=f"{meeting.title}",
        description=(meeting.description or "")
        + (f"\n\n{TYPE_LABELS.get(meeting.type, '')}{with_lead}"),
        location=meeting.location,
        status=status,
        sequence=meeting.sequence,
        organizer_name=meeting.host.user.full_name,
        organizer_email=meeting.host.user.email,
        updated_at=meeting.updated_at,
    )


def meeting_ics(meeting: Meeting) -> str:
    return build_calendar([_ics_event(meeting)], meeting.title)


def export_ics(
    db: Session, member: MemberContext, start: datetime, end: datetime, host_id: uuid.UUID | None
) -> str:
    _require_access(member)
    query = _visible(select(Meeting), member).where(
        Meeting.starts_at < end, Meeting.ends_at > start, Meeting.status != "cancelled"
    )
    if host_id:
        query = query.where(Meeting.host_membership_id == host_id)
    meetings = list(db.scalars(query.order_by(Meeting.starts_at).limit(2000)).unique())
    return build_calendar([_ics_event(m) for m in meetings], f"{member.organization.name} · Relay")
