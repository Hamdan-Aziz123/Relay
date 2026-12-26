"""Request/response models for the calendar and meetings (Phase 7)."""

import uuid
from datetime import date, datetime, time
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, field_validator

from app.schemas.leads import MemberRef

MeetingType = Literal["site_visit", "call", "proposal", "internal"]
MeetingStatus = Literal["pending", "confirmed", "rescheduled", "cancelled", "completed"]

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Location = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]


class MeetingLead(BaseModel):
    id: uuid.UUID
    full_name: str
    email: str | None
    phone: str | None


class ReminderOut(BaseModel):
    kind: Literal["customer_email", "host_in_app"]
    send_at: datetime
    status: str
    sent_at: datetime | None


class HistoryOut(BaseModel):
    action: str
    actor: MemberRef | None
    details: dict[str, object]
    created_at: datetime


class MeetingOut(BaseModel):
    id: uuid.UUID
    title: str
    type: MeetingType
    status: MeetingStatus
    starts_at: datetime
    ends_at: datetime
    timezone: str
    location: str | None
    description: str | None
    lead: MeetingLead | None
    host: MemberRef
    cancel_reason: str | None
    outside_hours: bool
    sequence: int
    can_edit: bool
    created_at: datetime
    updated_at: datetime


class MeetingDetail(MeetingOut):
    reminders: list[ReminderOut]
    history: list[HistoryOut]


class MeetingCreate(BaseModel):
    title: Title
    type: MeetingType = "site_visit"
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    lead_id: uuid.UUID | None = None
    host_membership_id: uuid.UUID | None = None  # default: you
    location: Location | None = None
    description: Description | None = None
    needs_confirmation: bool = False  # status "pending" until someone confirms
    allow_outside_hours: bool = False  # managers only


class MeetingUpdate(BaseModel):
    sequence: int  # the version you loaded; stale edits are refused
    title: Title | None = None
    type: MeetingType | None = None
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None
    host_membership_id: uuid.UUID | None = None
    location: Location | None = None
    description: Description | None = None
    status: Literal["confirmed", "completed"] | None = None
    allow_outside_hours: bool = False


class MeetingCancel(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class BusyBlock(BaseModel):
    starts_at: datetime
    ends_at: datetime  # includes the buffer
    title: str | None  # hidden for meetings you may not see


class FreeSlot(BaseModel):
    starts_at: datetime
    ends_at: datetime


class Availability(BaseModel):
    host: MemberRef
    date: date
    timezone: str
    working: bool
    work_start: datetime | None
    work_end: datetime | None
    busy: list[BusyBlock]
    free: list[FreeSlot]


class CalendarProviderOut(BaseModel):
    key: str
    name: str
    status: Literal["active", "coming_later"]


class CalendarSettingsOut(BaseModel):
    timezone: str
    work_days: list[int]
    work_start: time
    work_end: time
    buffer_minutes: int
    default_duration_minutes: int
    customer_reminder_hours: int
    host_reminder_minutes: int
    send_customer_emails: bool
    providers: list[CalendarProviderOut]


class CalendarSettingsUpdate(BaseModel):
    work_days: list[int] | None = Field(default=None, min_length=1, max_length=7)
    work_start: time | None = None
    work_end: time | None = None
    buffer_minutes: int | None = Field(default=None, ge=0, le=120)
    default_duration_minutes: int | None = Field(default=None, ge=15, le=480)
    customer_reminder_hours: int | None = Field(default=None, ge=0, le=168)
    host_reminder_minutes: int | None = Field(default=None, ge=0, le=1440)
    send_customer_emails: bool | None = None

    @field_validator("work_days")
    @classmethod
    def valid_days(cls, value: list[int] | None) -> list[int] | None:
        if value is None:
            return value
        if any(day < 1 or day > 7 for day in value):
            raise ValueError("Days are 1 (Monday) to 7 (Sunday).")
        return sorted(set(value))
