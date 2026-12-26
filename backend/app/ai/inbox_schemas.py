"""What the AI must answer for email drafts, summaries and sentiment (Phase 6).

Same rules as qualification: Ollama gets the JSON schema, Pydantic checks the
answer, nothing that doesn't fit is used.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.ai.schemas import require_all_fields


def _clean_list(value: object) -> object:
    if isinstance(value, list):
        return [str(item).strip()[:200] for item in value if str(item).strip()][:10]
    return value


class EmailDraftOutput(BaseModel):
    model_config = ConfigDict(extra="ignore", title="EmailDraftOutput")

    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=6000)
    tone_used: str = Field(default="professional", max_length=40)
    assumptions: list[str] = Field(default_factory=list, max_length=10)
    needs_info: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("subject", "body", mode="before")
    @classmethod
    def strip(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    _lists = field_validator("assumptions", "needs_info", mode="before")(_clean_list)


class ConversationSummary(BaseModel):
    model_config = ConfigDict(extra="ignore", title="ConversationSummary")

    overview: str = Field(default="", max_length=600)
    requirements: list[str] = Field(default_factory=list, max_length=10)
    decisions: list[str] = Field(default_factory=list, max_length=10)
    outstanding_questions: list[str] = Field(default_factory=list, max_length=10)
    commitments: list[str] = Field(default_factory=list, max_length=10)
    next_steps: list[str] = Field(default_factory=list, max_length=10)

    _lists = field_validator(
        "requirements",
        "decisions",
        "outstanding_questions",
        "commitments",
        "next_steps",
        mode="before",
    )(_clean_list)


class SentimentResult(BaseModel):
    model_config = ConfigDict(extra="ignore", title="SentimentResult")

    label: Literal["positive", "neutral", "negative"]
    confidence: float = Field(ge=0, le=1)
    reason: str = Field(default="", max_length=200)

    @field_validator("label", mode="before")
    @classmethod
    def lower(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value


def schema_for(model: type[BaseModel]) -> dict[str, Any]:
    schema = model.model_json_schema()
    require_all_fields(schema)
    return schema
