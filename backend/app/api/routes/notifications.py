"""Bell menu (Phase 9). Everyone sees only their own notifications."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentMember, DbSession
from app.schemas.notifications import NotificationPage, NotificationPrefs, UnreadCount
from app.services import notification_service

router = APIRouter(tags=["notifications"])


@router.get("/notifications", response_model=NotificationPage)
def list_notifications(
    member: CurrentMember,
    db: DbSession,
    tab: Literal["all", "approvals", "failures", "mentions"] = "all",
    unread_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> NotificationPage:
    return notification_service.list_notifications(db, member, tab, unread_only, limit)


@router.get("/notifications/unread-count", response_model=UnreadCount)
def get_unread_count(member: CurrentMember, db: DbSession) -> UnreadCount:
    return UnreadCount(unread_count=notification_service.unread_count(db, member))


@router.post("/notifications/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
def read_one(notification_id: uuid.UUID, member: CurrentMember, db: DbSession) -> Response:
    notification_service.mark_read(db, member, notification_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/notifications/read-all", response_model=UnreadCount)
def read_all(member: CurrentMember, db: DbSession) -> UnreadCount:
    notification_service.mark_all_read(db, member)
    return UnreadCount(unread_count=0)


@router.get("/me/notification-preferences", response_model=NotificationPrefs)
def get_preferences(member: CurrentMember) -> NotificationPrefs:
    return notification_service.get_prefs(member)


@router.put("/me/notification-preferences", response_model=NotificationPrefs)
def set_preferences(
    body: NotificationPrefs, member: CurrentMember, db: DbSession
) -> NotificationPrefs:
    return notification_service.set_prefs(db, member, body)
