"""Calendar and meetings (Phase 7)."""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.deps import DbSession, MemberContext, require
from app.schemas.calendar import (
    Availability,
    CalendarSettingsOut,
    CalendarSettingsUpdate,
    MeetingCancel,
    MeetingCreate,
    MeetingDetail,
    MeetingOut,
    MeetingStatus,
    MeetingType,
    MeetingUpdate,
)
from app.services import calendar_service

router = APIRouter(tags=["calendar"])

Member = Annotated[MemberContext, Depends(require("meetings.manage"))]
Admin = Annotated[MemberContext, Depends(require("org.settings"))]


def _ics(content: str, filename: str) -> Response:
    return Response(
        content=content,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/calendar/settings", response_model=CalendarSettingsOut)
def get_settings(member: Member, db: DbSession) -> CalendarSettingsOut:
    row = calendar_service.get_settings_row(db, member.organization.id)
    db.commit()
    return calendar_service.settings_out(row, member.organization)


@router.patch("/calendar/settings", response_model=CalendarSettingsOut)
def update_settings(
    body: CalendarSettingsUpdate, member: Admin, db: DbSession
) -> CalendarSettingsOut:
    row = calendar_service.update_settings(db, member, body)
    return calendar_service.settings_out(row, member.organization)


@router.get("/calendar/availability", response_model=Availability)
def get_availability(
    member: Member,
    db: DbSession,
    day: Annotated[date, Query(alias="date")],
    host_id: uuid.UUID | None = None,
    duration: Annotated[int | None, Query(ge=15, le=720)] = None,
) -> Availability:
    return calendar_service.availability(db, member, host_id, day, duration)


@router.get("/calendar/export.ics", summary="Download meetings as an .ics file")
def export_ics(
    member: Member,
    db: DbSession,
    start: Annotated[datetime | None, Query(alias="from")] = None,
    end: Annotated[datetime | None, Query(alias="to")] = None,
    host_id: uuid.UUID | None = None,
) -> Response:
    begin = start or datetime.now(UTC) - timedelta(days=30)
    finish = end or begin + timedelta(days=120)
    return _ics(
        calendar_service.export_ics(db, member, begin, finish, host_id), "relay-calendar.ics"
    )


@router.get("/meetings", response_model=list[MeetingOut])
def list_meetings(
    member: Member,
    db: DbSession,
    start: Annotated[datetime, Query(alias="from")],
    end: Annotated[datetime, Query(alias="to")],
    host_id: uuid.UUID | None = None,
    type: MeetingType | None = None,
    status: MeetingStatus | None = None,
    lead_id: uuid.UUID | None = None,
) -> list[MeetingOut]:
    return calendar_service.list_meetings(
        db,
        member,
        start=start,
        end=end,
        host_id=host_id,
        meeting_type=type,
        status=status,
        lead_id=lead_id,
    )


@router.post("/meetings", response_model=MeetingDetail, status_code=status.HTTP_201_CREATED)
def create_meeting(body: MeetingCreate, member: Member, db: DbSession) -> MeetingDetail:
    meeting = calendar_service.create(db, member, body)
    return calendar_service.meeting_detail(db, member, meeting)


@router.get("/meetings/{meeting_id}.ics", summary="One meeting as an .ics file")
def meeting_ics(meeting_id: uuid.UUID, member: Member, db: DbSession) -> Response:
    meeting = calendar_service.get_meeting(db, member, meeting_id)
    return _ics(calendar_service.meeting_ics(meeting), "meeting.ics")


@router.get("/meetings/{meeting_id}", response_model=MeetingDetail)
def get_meeting(meeting_id: uuid.UUID, member: Member, db: DbSession) -> MeetingDetail:
    meeting = calendar_service.get_meeting(db, member, meeting_id)
    return calendar_service.meeting_detail(db, member, meeting)


@router.patch("/meetings/{meeting_id}", response_model=MeetingDetail)
def update_meeting(
    meeting_id: uuid.UUID, body: MeetingUpdate, member: Member, db: DbSession
) -> MeetingDetail:
    meeting = calendar_service.update(db, member, meeting_id, body)
    return calendar_service.meeting_detail(db, member, meeting)


@router.post("/meetings/{meeting_id}/cancel", response_model=MeetingDetail)
def cancel_meeting(
    meeting_id: uuid.UUID, body: MeetingCancel, member: Member, db: DbSession
) -> MeetingDetail:
    meeting = calendar_service.cancel(db, member, meeting_id, body.reason)
    return calendar_service.meeting_detail(db, member, meeting)
