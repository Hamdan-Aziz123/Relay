"""Request and response shapes for automations (Phase 8)."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.leads import MemberRef

WorkflowStatus = Literal["draft", "active", "paused"]
RunStatus = Literal["running", "waiting_for_approval", "completed", "failed", "cancelled"]


class Position(BaseModel):
    model_config = ConfigDict(extra="ignore")
    x: float = 0
    y: float = 0


class NodeIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(min_length=1, max_length=40)
    type: str = Field(min_length=1, max_length=60)
    label: str | None = Field(default=None, max_length=120)
    position: Position = Field(default_factory=Position)
    config: dict[str, Any] = Field(default_factory=dict)


class EdgeIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(min_length=1, max_length=160)
    source: str = Field(min_length=1, max_length=40)
    target: str = Field(min_length=1, max_length=40)
    handle: str = Field(default="out", max_length=20)


class Definition(BaseModel):
    nodes: list[NodeIn] = Field(default_factory=list, max_length=60)
    edges: list[EdgeIn] = Field(default_factory=list, max_length=120)


class WorkflowCreate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    template_key: str | None = Field(default=None, max_length=60)


class WorkflowUpdate(BaseModel):
    revision: int = Field(ge=1)
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    definition: Definition | None = None

    @field_validator("name")
    @classmethod
    def strip(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Give the workflow a name")
        return value.strip() if value else value


class IssueOut(BaseModel):
    message: str
    node_id: str | None
    severity: Literal["error", "warning"]


class VersionOut(BaseModel):
    version: int
    created_at: datetime
    published_by: MemberRef | None


class WorkflowItem(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    status: WorkflowStatus
    trigger_type: str | None
    trigger_label: str | None
    version: int | None
    runs_7d: int
    failed_7d: int
    success_rate: float | None
    last_run_at: datetime | None
    last_run_status: RunStatus | None
    created_by: MemberRef | None
    updated_at: datetime


class WorkflowDetail(WorkflowItem):
    draft_definition: dict[str, Any]
    revision: int
    issues: list[IssueOut]
    has_unpublished_changes: bool
    versions: list[VersionOut]
    can_manage: bool


class WorkflowStats(BaseModel):
    total: int
    active: int
    runs_today: int
    success_rate_7d: float | None
    failed_open: int
    waiting_for_approval: int


class LeadRef(BaseModel):
    id: uuid.UUID
    full_name: str


class RunItem(BaseModel):
    id: uuid.UUID
    workflow_id: uuid.UUID
    workflow_name: str
    lead: LeadRef | None
    status: RunStatus
    is_test: bool
    version_number: int | None
    trigger_type: str
    started_at: datetime
    finished_at: datetime | None
    error_summary: str | None
    steps_done: int
    steps_total: int


class StepOut(BaseModel):
    id: uuid.UUID
    node_id: str
    node_type: str
    label: str
    status: str
    attempt: int
    max_attempts: int
    input: dict[str, Any]
    output: dict[str, Any]
    output_handle: str | None
    error_code: str | None
    error_message: str | None
    error_help: str | None
    technical_details: str | None
    attempt_log: list[dict[str, Any]]
    idempotency_key: str
    run_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    waiting_for_approval: bool
    can_decide: bool


class RunDetail(RunItem):
    definition: dict[str, Any]
    trigger_payload: dict[str, Any]
    steps: list[StepOut]
    previous_runs: list[RunItem]
    can_retry: bool
    can_cancel: bool
    show_technical: bool


class RunPage(BaseModel):
    items: list[RunItem]
    total: int


class DecisionIn(BaseModel):
    decision: Literal["approved", "rejected"]
    comment: str | None = Field(default=None, max_length=500)


class TestRunIn(BaseModel):
    lead_id: uuid.UUID


class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    member_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)


class GroupOut(BaseModel):
    id: uuid.UUID
    name: str
    members: list[MemberRef]


class DevFlags(BaseModel):
    available: bool
    simulate_email_outage: bool


class DevFlagsUpdate(BaseModel):
    simulate_email_outage: bool
