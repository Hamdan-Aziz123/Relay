"""Request/response models for the inbox, drafts and approvals (Phase 6)."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field, StringConstraints

from app.schemas.leads import MemberRef, StageOut

InboxView = Literal["all", "unread", "mine", "needs_response", "archived"]
DraftStatus = Literal[
    "generating",
    "draft",
    "submitted",
    "approved",
    "rejected",
    "withdrawn",
    "sending",
    "sent",
    "failed",
]
RefineAction = Literal["regenerate", "shorter", "more_professional", "improve_tone"]

Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000)]
Subject = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class LeadBrief(BaseModel):
    id: uuid.UUID
    full_name: str
    email: str | None
    phone: str | None
    company_name: str | None
    location: str | None
    budget_amount: float | None
    budget_currency: str
    score: int | None
    priority: str | None
    qualification_status: str
    stage: StageOut
    owner: MemberRef | None


class ConversationListItem(BaseModel):
    id: uuid.UUID
    subject: str
    status: str
    lead: LeadBrief
    last_message_at: datetime
    last_message_preview: str | None
    unread_count: int
    needs_response: bool
    sentiment_latest: str | None
    has_pending_approval: bool


class ConversationPage(BaseModel):
    items: list[ConversationListItem]
    total: int
    page: int
    page_size: int
    counts: dict[str, int]


class MessageOut(BaseModel):
    id: uuid.UUID
    direction: Literal["inbound", "outbound", "internal_note"]
    author: MemberRef | None
    from_address: str | None
    to_address: str | None
    subject: str | None
    body_text: str
    sentiment: str | None
    sentiment_confidence: float | None
    delivery_status: str | None
    sent_at: datetime | None
    created_at: datetime


class ApprovalOut(BaseModel):
    decision: str
    decided_by: MemberRef | None
    comment: str | None
    draft_version: int
    decided_at: datetime


class DraftOut(BaseModel):
    id: uuid.UUID
    source: Literal["ai", "manual"]
    status: DraftStatus
    version: int
    subject: str
    body: str
    instructions: str | None
    assumptions: list[str]
    needs_info: list[str]
    edited: bool
    error_message: str | None
    created_by: MemberRef | None
    submitted_at: datetime | None
    approvals: list[ApprovalOut]
    created_at: datetime
    updated_at: datetime


class DraftPermissions(BaseModel):
    can_reply: bool
    can_approve: bool
    approval_required: bool


class ConversationDetail(BaseModel):
    id: uuid.UUID
    subject: str
    status: str
    lead: LeadBrief
    unread_count: int
    needs_response: bool
    sentiment_latest: str | None
    summary: dict[str, object] | None
    summary_updated_at: datetime | None
    summary_status: str | None  # queued | running | failed (latest summary task)
    active_draft: DraftOut | None
    permissions: DraftPermissions
    simulator_enabled: bool
    created_at: datetime


class ConversationUpdate(BaseModel):
    status: Literal["open", "closed", "archived"] | None = None
    needs_response: bool | None = None


class NoteCreate(BaseModel):
    body: Body


class DraftGenerate(BaseModel):
    instructions: Short | None = None


class ManualDraftCreate(BaseModel):
    subject: Subject
    body: Body


class DraftRefine(BaseModel):
    action: RefineAction
    instructions: Short | None = None


class DraftUpdate(BaseModel):
    version: int
    subject: Subject | None = None
    body: Body | None = None


class DraftDecision(BaseModel):
    comment: Short | None = None


class DraftReject(BaseModel):
    comment: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class InboundEmail(BaseModel):
    """A customer email, as the reply simulator (or a future IMAP adapter) sends it."""

    from_email: EmailStr
    subject: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""
    body: Body
    conversation_id: uuid.UUID | None = None
    in_reply_to: Annotated[str, StringConstraints(max_length=300)] | None = None


class InboundResult(BaseModel):
    conversation_id: uuid.UUID
    message_id: uuid.UUID


class TestEmailResult(BaseModel):
    ok: bool
    to: str
    message: str
    mailpit_url: str | None = Field(default=None)
