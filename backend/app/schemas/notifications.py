"""Bell menu and notification preferences (Phase 9)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Category = Literal["assignments", "leads", "meetings", "automation", "approvals", "failures"]


class NotificationOut(BaseModel):
    id: uuid.UUID
    type: str
    category: str
    title: str
    body: str | None
    link: str | None
    read: bool
    created_at: datetime


class NotificationPage(BaseModel):
    items: list[NotificationOut]
    unread_count: int


class UnreadCount(BaseModel):
    unread_count: int


class NotificationPrefs(BaseModel):
    muted: list[Category] = Field(default_factory=list)
    email_digest: bool = False
