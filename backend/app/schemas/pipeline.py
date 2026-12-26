"""CRM pipeline board (Pipeline and AIStates boards) and pipeline settings."""

import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.schemas.leads import MemberRef, PipelineOut, Priority, Source, StageOut

BoardSort = Literal["last_activity", "created", "value", "score", "manual"]
StageColor = Literal["blue", "violet", "cyan", "amber", "green", "slate", "red", "teal"]

# Shown in the "Move to Lost" dialog (AIStates board). Stored as text, so the
# list can grow without a migration.
LOST_REASONS: tuple[str, ...] = (
    "Chose another agency",
    "Found a property elsewhere",
    "Budget too low",
    "Not ready to buy",
    "No response",
    "Not a fit",
    "Other",
)


class BoardCard(BaseModel):
    id: uuid.UUID
    stage_id: uuid.UUID
    version: int
    full_name: str
    score: int | None
    qualification_status: str
    priority: Priority | None
    interest: str | None
    location: str | None
    source: Source
    deal_value: float | None
    currency: str
    owner: MemberRef | None
    last_activity_at: datetime
    next_follow_up_at: datetime | None
    next_follow_up_note: str | None


class BoardColumn(BaseModel):
    stage: StageOut
    count: int
    total_value: float
    cards: list[BoardCard]
    # Where "Load more" continues; None when every card is already shown.
    next_offset: int | None


class PipelineSummary(BaseModel):
    id: uuid.UUID
    name: str
    is_default: bool


class BoardResponse(BaseModel):
    pipeline: PipelineOut
    pipelines: list[PipelineSummary]
    columns: list[BoardColumn]
    total_count: int
    total_value: float
    currency: str
    lost_reasons: list[str]


class ColumnPage(BaseModel):
    cards: list[BoardCard]
    next_offset: int | None


class BoardFilters(BaseModel):
    q: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None
    owner: list[str] = Field(default_factory=list)  # membership ids or "unassigned"
    priority: list[Priority] = Field(default_factory=list)
    created_from: date | None = None


LostReason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
LostDetails = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class StageMove(BaseModel):
    """Drop a card on a stage. `version` is the one the board showed."""

    stage_id: uuid.UUID
    version: int = Field(ge=1)
    lost_reason: LostReason | None = None
    lost_details: LostDetails | None = None
    # The cards just above and below the drop point (manual order). Optional.
    after_id: uuid.UUID | None = None
    before_id: uuid.UUID | None = None


class ReopenRequest(BaseModel):
    """Move a Won or Lost lead back to an open stage (default: the first one)."""

    version: int = Field(ge=1)
    stage_id: uuid.UUID | None = None


class StageMoveResult(BaseModel):
    card: BoardCard
    from_stage: StageOut
    to_stage: StageOut
    # What the lead had before, so "Undo" can put it back exactly.
    previous_lost_reason: str | None
    previous_lost_details: str | None


# ---------------------------------------------------------------- settings

Name80 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Name40 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


class PipelineCreate(BaseModel):
    name: Name80


class PipelineUpdate(BaseModel):
    name: Name80 | None = None
    is_default: Literal[True] | None = None  # make this one the default


class StageCreate(BaseModel):
    name: Name40
    color: StageColor = "blue"


class StageUpdate(BaseModel):
    name: Name40 | None = None
    color: StageColor | None = None


class StageOrder(BaseModel):
    """Order of the *open* stages. Won and Lost always stay last."""

    stage_ids: list[uuid.UUID] = Field(min_length=1, max_length=20)


class PipelineAdmin(PipelineOut):
    is_default: bool
    lead_counts: dict[str, int]  # stage id → number of leads (incl. archived)
