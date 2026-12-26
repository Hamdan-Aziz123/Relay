"""⌘K search, personal page settings and the admin sessions list (Phase 10)."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

SectionKey = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,39}$")]


class SearchLead(BaseModel):
    id: uuid.UUID
    name: str
    detail: str | None  # email, phone or company
    stage: str


class SearchConversation(BaseModel):
    id: uuid.UUID
    subject: str
    lead_name: str


class SearchWorkflow(BaseModel):
    id: uuid.UUID
    name: str
    status: str


class SearchResults(BaseModel):
    query: str
    leads: list[SearchLead]
    conversations: list[SearchConversation]
    workflows: list[SearchWorkflow]


class UiPrefs(BaseModel):
    dashboard_hidden: list[SectionKey] = Field(default_factory=list, max_length=30)


class OrgSessionOut(BaseModel):
    id: uuid.UUID
    user_name: str
    user_email: str
    role: str
    created_at: datetime
    last_seen_at: datetime
    user_agent: str | None
    ip_address: str | None
    current: bool
    can_revoke: bool
