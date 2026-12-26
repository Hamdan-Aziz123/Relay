"""AI agent settings, AI jobs and qualification history (Phase 5).

Organization ── AIAgentConfig      one per organization (what the AI knows, scoring rules)
Organization ──< AITask            every AI job and how it ended
Lead ──< LeadQualification         every qualification result (history kept)
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, ForeignKey, Integer, Numeric, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models._types import created_at_column, updated_at_column, uuid_pk


def _org_fk(unique: bool = False) -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        unique=unique,
    )


class AIAgentConfig(Base):
    __tablename__ = "ai_agent_configs"

    id: Mapped[uuid.UUID] = uuid_pk()
    organization_id: Mapped[uuid.UUID] = _org_fk(unique=True)
    agent_name: Mapped[str] = mapped_column(Text, nullable=False, default="Relay Assistant")
    business_name: Mapped[str] = mapped_column(Text, nullable=False)
    business_description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    industry: Mapped[str] = mapped_column(Text, nullable=False, default="real_estate")
    default_language: Mapped[str] = mapped_column(Text, nullable=False, default="en")
    business_services: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    qualification_instructions: Mapped[str] = mapped_column(Text, nullable=False, default="")
    required_fields: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    scoring_weights: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    priority_rules: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    confidence_threshold: Mapped[Decimal] = mapped_column(
        Numeric(3, 2), nullable=False, default=Decimal("0.70")
    )
    tone: Mapped[str] = mapped_column(Text, nullable=False, default="professional")
    email_instructions: Mapped[str] = mapped_column(Text, nullable=False, default="")
    provider: Mapped[str] = mapped_column(Text, nullable=False, default="ollama")
    model: Mapped[str] = mapped_column(Text, nullable=False, default="llama3.2:3b")
    temperature: Mapped[Decimal] = mapped_column(
        Numeric(3, 2), nullable=False, default=Decimal("0.10")
    )
    timeout_s: Mapped[int] = mapped_column(Integer, nullable=False, default=90)
    auto_qualify_new_leads: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Communication style and approvals (Phase 6)
    email_signature: Mapped[str] = mapped_column(Text, nullable=False, default="")
    response_length: Mapped[str] = mapped_column(Text, nullable=False, default="medium")
    require_email_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    agents_can_self_approve: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    analyze_sentiment: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Phase 10: summarize a conversation every N messages (0 = off).
    auto_summary_after: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class AITask(Base):
    __tablename__ = "ai_tasks"

    id: Mapped[uuid.UUID] = uuid_pk()
    organization_id: Mapped[uuid.UUID] = _org_fk()
    type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="queued")
    trigger: Mapped[str] = mapped_column(Text, nullable=False, default="system")
    requested_by_membership_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organization_memberships.id", ondelete="SET NULL")
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    provider: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(Text)
    prompt_version: Mapped[str | None] = mapped_column(Text)
    input_hash: Mapped[str | None] = mapped_column(Text)
    raw_output: Mapped[str | None] = mapped_column(Text)
    parsed_output: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_code: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    celery_task_id: Mapped[str | None] = mapped_column(Text)
    queued_at: Mapped[datetime] = created_at_column()
    started_at: Mapped[datetime | None] = mapped_column()
    finished_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = updated_at_column()


class LeadQualification(Base):
    __tablename__ = "lead_qualifications"

    id: Mapped[uuid.UUID] = uuid_pk()
    organization_id: Mapped[uuid.UUID] = _org_fk()
    lead_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False
    )
    ai_task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ai_tasks.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(Text, nullable=False)  # completed | needs_review
    extracted: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    field_confidences: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    confidence: Mapped[Decimal] = mapped_column(Numeric(3, 2), nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    score_breakdown: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    priority: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    missing_info: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    next_action: Mapped[str | None] = mapped_column(Text)
    review_reasons: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    model: Mapped[str | None] = mapped_column(Text)
    prompt_version: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = created_at_column()
