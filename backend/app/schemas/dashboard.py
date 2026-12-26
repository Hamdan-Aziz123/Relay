"""Dashboard overview (Phase 9)."""

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.leads import NextAction

Range = Literal["7d", "30d", "90d", "365d"]


class Kpi(BaseModel):
    key: str
    label: str
    value: float
    previous: float | None  # None for snapshot numbers (no "vs previous period")
    delta_pct: float | None
    unit: Literal["count", "pkr", "percent"]


class WeekPoint(BaseModel):
    week_start: date
    new: int
    qualified: int
    won: int


class StagePoint(BaseModel):
    stage_id: uuid.UUID
    name: str
    kind: str
    color: str
    count: int
    value: float


class SourcePoint(BaseModel):
    source: str
    count: int


class ActivityItem(BaseModel):
    lead_id: uuid.UUID
    lead_name: str
    summary: str
    actor: str | None
    type: str
    created_at: datetime


class AiBlock(BaseModel):
    tasks: int
    succeeded: int
    needs_review: int
    failed: int
    avg_duration_ms: int | None
    qualified_leads: int


class FailureItem(BaseModel):
    run_id: uuid.UUID
    workflow_name: str
    lead_name: str | None
    error_summary: str | None
    started_at: datetime


class WorkflowBlock(BaseModel):
    runs: int
    completed: int
    failed: int
    failed_open: int
    waiting_for_approval: int
    recent_failures: list[FailureItem]


class NextActionItem(BaseModel):
    lead_id: uuid.UUID
    lead_name: str
    owner_name: str | None
    action: NextAction


class DashboardOverview(BaseModel):
    range: Range
    period_start: datetime
    period_end: datetime
    scope: Literal["all", "assigned"]
    timezone: str
    currency: str
    kpis: list[Kpi]
    weekly: list[WeekPoint]
    pipeline_name: str | None
    pipeline: list[StagePoint]
    sources: list[SourcePoint]
    recent_activity: list[ActivityItem]
    ai: AiBlock
    workflows: WorkflowBlock | None
    next_actions: list[NextActionItem] = Field(default_factory=list)
    generated_at: datetime
