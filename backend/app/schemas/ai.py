"""Request/response models for AI qualification and the AI Agent page (Phase 5)."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

from app.ai.scoring import FACTORS

AITaskStatus = Literal["queued", "running", "succeeded", "needs_review", "failed"]
ProviderName = Literal["ollama", "rules"]
RequiredField = Literal[
    "intent", "budget", "location", "timeline", "property_type", "contact_phone"
]

Text120 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Text60 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class AITaskOut(BaseModel):
    id: uuid.UUID
    type: str
    entity_type: str
    entity_id: uuid.UUID
    entity_name: str | None = None
    status: AITaskStatus
    trigger: str
    attempts: int
    model: str | None
    prompt_version: str | None
    error_code: str | None
    error_message: str | None
    duration_ms: int | None
    queued_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class ScoreFactorOut(BaseModel):
    key: str
    label: str
    weight: int
    value: float
    points: float
    reason: str


class QualificationOut(BaseModel):
    id: uuid.UUID
    status: Literal["completed", "needs_review"]
    score: int
    priority: Literal["low", "medium", "high"]
    confidence: float
    extracted: dict[str, Any]
    field_confidences: dict[str, float]
    factors: list[ScoreFactorOut]
    summary: str
    missing_info: list[str]
    next_action: str | None
    review_reasons: list[str]
    model: str | None
    prompt_version: str | None
    duration_ms: int | None
    created_at: datetime


class LeadQualificationResponse(BaseModel):
    lead_id: uuid.UUID
    qualification_status: str
    latest: QualificationOut | None
    history: list[QualificationOut]
    task: AITaskOut | None
    can_reanalyze: bool


class QueuedTask(BaseModel):
    task_id: uuid.UUID
    status: AITaskStatus


class AIAgentConfigOut(BaseModel):
    agent_name: str
    business_name: str
    business_description: str
    industry: str
    default_language: str
    business_services: list[str]
    qualification_instructions: str
    required_fields: list[str]
    scoring_weights: dict[str, int]
    priority_rules: dict[str, float]
    confidence_threshold: float
    provider: ProviderName
    model: str
    temperature: float
    timeout_s: int
    auto_qualify_new_leads: bool
    tone: str
    email_instructions: str
    email_signature: str
    response_length: Literal["short", "medium", "detailed"]
    require_email_approval: bool
    agents_can_self_approve: bool
    analyze_sentiment: bool
    auto_summary_after: int
    version: int
    updated_at: datetime


class PriorityRulesUpdate(BaseModel):
    high_min: int | None = Field(default=None, ge=1, le=100)
    medium_min: int | None = Field(default=None, ge=0, le=99)
    budget_min: float | None = Field(default=None, ge=0, le=100_000_000_000)
    budget_max: float | None = Field(default=None, ge=0, le=100_000_000_000)


def _validate_weights(value: dict[str, int] | None) -> dict[str, int] | None:
    if value is None:
        return value
    if set(value) != set(FACTORS):
        raise ValueError(f"Give a weight for each of: {', '.join(FACTORS)}.")
    if any(v < 0 or v > 100 for v in value.values()):
        raise ValueError("Each weight must be between 0 and 100.")
    if sum(value.values()) != 100:
        raise ValueError("Weights must add up to 100.")
    return value


class AIAgentConfigUpdate(BaseModel):
    version: int | None = None  # send the version you loaded, to avoid overwriting others
    agent_name: Text60 | None = None
    business_name: Text120 | None = None
    business_description: Annotated[str, StringConstraints(max_length=1000)] | None = None
    industry: Text60 | None = None
    default_language: Literal["en", "ur"] | None = None
    business_services: (
        list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]]
        | None
    ) = Field(default=None, max_length=20)
    qualification_instructions: Annotated[str, StringConstraints(max_length=1500)] | None = None
    required_fields: list[RequiredField] | None = Field(default=None, max_length=6)
    scoring_weights: dict[str, int] | None = None
    priority_rules: PriorityRulesUpdate | None = None
    confidence_threshold: float | None = Field(default=None, ge=0.3, le=0.95)
    provider: ProviderName | None = None
    model: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9._:/-]{1,100}$")
        ]
        | None
    ) = None
    temperature: float | None = Field(default=None, ge=0, le=1)
    timeout_s: int | None = Field(default=None, ge=10, le=300)
    auto_qualify_new_leads: bool | None = None
    tone: Literal["professional", "friendly", "formal", "conversational"] | None = None
    email_instructions: Annotated[str, StringConstraints(max_length=1500)] | None = None
    email_signature: Annotated[str, StringConstraints(max_length=500)] | None = None
    response_length: Literal["short", "medium", "detailed"] | None = None
    require_email_approval: bool | None = None
    agents_can_self_approve: bool | None = None
    analyze_sentiment: bool | None = None
    auto_summary_after: int | None = Field(default=None, ge=0, le=50)

    @field_validator("scoring_weights")
    @classmethod
    def weights_total_100(cls, value: dict[str, int] | None) -> dict[str, int] | None:
        return _validate_weights(value)

    @field_validator("required_fields")
    @classmethod
    def unique_fields(cls, value: list[str] | None) -> list[str] | None:
        return list(dict.fromkeys(value)) if value is not None else value


class PreviewRequest(BaseModel):
    sample: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=2000)]
    # Unsaved settings from the page, so the admin can try them before saving.
    qualification_instructions: Annotated[str, StringConstraints(max_length=1500)] | None = None
    required_fields: list[RequiredField] | None = None
    scoring_weights: dict[str, int] | None = None
    confidence_threshold: float | None = Field(default=None, ge=0.3, le=0.95)

    @field_validator("scoring_weights")
    @classmethod
    def weights_total_100(cls, value: dict[str, int] | None) -> dict[str, int] | None:
        return _validate_weights(value)


class PreviewResponse(BaseModel):
    status: Literal["completed", "needs_review"]
    score: int
    priority: str
    confidence: float
    extracted: dict[str, Any]
    factors: list[ScoreFactorOut]
    missing_info: list[str]
    review_reasons: list[str]
    summary: str
    model: str
    provider: str
    duration_ms: int


class ModelInfoOut(BaseModel):
    name: str
    size_bytes: int | None = None
    quantization: str | None = None


class AIStatusResponse(BaseModel):
    available: bool
    provider: str
    configured_model: str
    model_installed: bool
    models: list[ModelInfoOut]
    error_code: str | None = None
    message: str | None = None


class AITestResponse(BaseModel):
    ok: bool
    provider: str
    model: str
    duration_ms: int | None = None
    error_code: str | None = None
    message: str | None = None
