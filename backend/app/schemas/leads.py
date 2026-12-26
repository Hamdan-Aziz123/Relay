"""Leads, inquiries, activities and notes (Leads and Lead details boards)."""

import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field, StringConstraints, field_validator

Text120 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]
Source = Literal[
    "website_form",
    "manual",
    "referral",
    "email",
    "social_media",
    "campaign",
    "phone_call",
    "import",
    "other",
]
Priority = Literal["low", "medium", "high"]
View = Literal["all", "mine", "unassigned", "needs_review", "archived"]
SortField = Literal["created_at", "last_activity_at", "full_name", "score"]

SOURCE_LABELS: dict[str, str] = {
    "website_form": "Website",
    "manual": "Manual entry",
    "referral": "Referral",
    "email": "Email",
    "social_media": "Social Media",
    "campaign": "Campaign",
    "phone_call": "Phone call",
    "import": "Import",
    "other": "Other",
}


class StageOut(BaseModel):
    id: uuid.UUID
    name: str
    kind: Literal["open", "won", "lost"]
    color: str
    position: int


class PipelineOut(BaseModel):
    id: uuid.UUID
    name: str
    stages: list[StageOut]


class MemberRef(BaseModel):
    membership_id: uuid.UUID
    full_name: str


class NextAction(BaseModel):
    """A suggestion only (Phase 10). `tone`: urgent | warning | info | ai."""

    code: str
    label: str
    tone: Literal["urgent", "warning", "info", "ai"]


class LeadListItem(BaseModel):
    id: uuid.UUID
    full_name: str
    email: str | None
    phone: str | None
    company_name: str | None
    source: Source
    stage: StageOut
    score: int | None
    priority: Priority | None
    qualification_status: str
    owner: MemberRef | None
    last_activity_at: datetime
    last_activity_summary: str | None
    created_at: datetime
    archived_at: datetime | None
    next_action: NextAction | None = None


class LeadListResponse(BaseModel):
    items: list[LeadListItem]
    total: int
    page: int
    page_size: int


class LeadCounts(BaseModel):
    all: int
    mine: int
    unassigned: int
    needs_review: int
    archived: int


class LeadPermissions(BaseModel):
    can_edit: bool
    can_assign: bool
    can_move_stage: bool
    can_archive: bool
    can_delete: bool


class LeadRef(BaseModel):
    id: uuid.UUID
    full_name: str


class LeadDetail(LeadListItem):
    first_name: str
    last_name: str | None
    location: str | None
    interest: str | None
    budget_amount: float | None
    budget_currency: str
    budget_text: str | None
    timeline_text: str | None
    requirements: str | None
    deal_value: float | None
    lost_reason: str | None
    lost_details: str | None
    version: int  # goes up on every stage move (Phase 4)
    next_follow_up_at: datetime | None
    next_follow_up_note: str | None
    last_contacted_at: datetime | None
    possible_duplicate_of: LeadRef | None
    inquiry_count: int
    note_count: int
    pipeline: PipelineOut
    permissions: LeadPermissions


class LeadCreate(BaseModel):
    first_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
    ]
    last_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] | None = None
    email: EmailStr | None = None
    phone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None
    company_name: Text120 | None = None
    source: Source = "manual"
    budget: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] | None = None
    location: Text120 | None = None
    requirements: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)] | None
    ) = None
    owner_membership_id: uuid.UUID | None = None
    stage_id: uuid.UUID | None = None


class LeadUpdate(BaseModel):
    first_name: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)] | None
    ) = None
    last_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] | None = None
    email: EmailStr | None = None
    phone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None
    company_name: Text120 | None = None
    source: Source | None = None
    budget: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] | None = None
    location: Text120 | None = None
    interest: Text120 | None = None
    timeline_text: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] | None
    ) = None
    requirements: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)] | None
    ) = None
    deal_value: float | None = Field(default=None, ge=0, lt=1e14)
    priority: Priority | None = None
    next_follow_up_at: datetime | None = None
    next_follow_up_note: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None
    ) = None
    owner_membership_id: uuid.UUID | None = None
    stage_id: uuid.UUID | None = None
    lost_reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = (
        None
    )
    lost_details: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None
    ) = None
    # Moving a Won or Lost lead back to an open stage must be explicit ("reopen").
    reopen: bool = False


class CreateLeadResponse(BaseModel):
    lead: LeadDetail
    created: bool
    matched_by: Literal["email", "phone", "none"]
    message: str


class DuplicateMatch(BaseModel):
    matched_by: Literal["email", "phone"]
    lead_id: uuid.UUID | None  # None when the match is a lead you can't open
    full_name: str | None
    stage_name: str | None
    owner_name: str | None


class DuplicateCheckResponse(BaseModel):
    match: DuplicateMatch | None


class BulkAction(BaseModel):
    lead_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)
    action: Literal["assign", "change_stage", "archive", "restore"]
    owner_membership_id: uuid.UUID | None = None
    unassign: bool = False
    stage_id: uuid.UUID | None = None
    lost_reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = (
        None
    )
    lost_details: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None
    ) = None


class BulkResult(BaseModel):
    updated: int
    skipped: int


class ActivityOut(BaseModel):
    id: uuid.UUID
    type: str
    summary: str
    actor_type: str
    actor_name: str | None
    details: dict[str, object]
    created_at: datetime


class InquiryOut(BaseModel):
    id: uuid.UUID
    reference_code: str
    source: Source
    full_name: str | None
    email: str | None
    phone: str | None
    company_name: str | None
    interest: str | None
    budget_text: str | None
    location: str | None
    timeline_text: str | None
    message: str | None
    consent: bool
    matched_by: Literal["email", "phone", "none"]
    created_at: datetime


class NoteOut(BaseModel):
    id: uuid.UUID
    body: str
    author_name: str | None
    author_membership_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
    can_edit: bool


class NoteWrite(BaseModel):
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


class LeadFilters(BaseModel):
    """Query-string filters shared by the list, counts and CSV export."""

    view: View = "all"
    q: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None
    stage: list[uuid.UUID] = Field(default_factory=list)
    priority: list[Priority] = Field(default_factory=list)
    source: list[Source] = Field(default_factory=list)
    owner: list[str] = Field(default_factory=list)  # membership ids or "unassigned"
    created_from: date | None = None
    created_to: date | None = None

    @field_validator("owner")
    @classmethod
    def valid_owner_tokens(cls, values: list[str]) -> list[str]:
        for value in values:
            if value != "unassigned":
                uuid.UUID(value)  # raises ValueError → 422
        return values
