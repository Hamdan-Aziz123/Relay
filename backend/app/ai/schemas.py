"""What the AI must answer, checked by Pydantic.

The model is asked to reply with JSON that matches `QualificationExtraction`.
Ollama is given the same JSON schema (`format=`), so most answers already fit;
Pydantic still checks every answer, because a small model can still return
something odd. Anything that doesn't fit is rejected, never "guessed into shape".

The AI only *extracts* facts here. It does not decide the score: that is done by
plain Python in scoring.py, with weights the organization controls.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Intent = Literal["buy", "sell", "rent", "invest", "service", "unknown"]
Urgency = Literal["low", "medium", "high", "unknown"]
_INTENTS = {"buy", "sell", "rent", "invest", "service", "unknown"}
_URGENCIES = {"low", "medium", "high", "unknown"}


class FieldConfidence(BaseModel):
    """How sure the model is about each important field (0 = guess, 1 = stated clearly)."""

    model_config = ConfigDict(extra="ignore")

    intent: float = Field(default=0.0, ge=0, le=1)
    budget: float = Field(default=0.0, ge=0, le=1)
    location: float = Field(default=0.0, ge=0, le=1)
    timeline: float = Field(default=0.0, ge=0, le=1)
    property_type: float = Field(default=0.0, ge=0, le=1)


class QualificationExtraction(BaseModel):
    """Facts the model found in the customer's message."""

    model_config = ConfigDict(extra="ignore")

    intent: Intent = "unknown"
    budget_amount: float | None = Field(default=None, ge=0, le=100_000_000_000)
    currency: str | None = Field(default=None, max_length=3)
    location: str | None = Field(default=None, max_length=120)
    preferred_area: str | None = Field(default=None, max_length=120)
    property_type: str | None = Field(default=None, max_length=80)
    size: str | None = Field(default=None, max_length=80)
    requirements: str | None = Field(default=None, max_length=300)
    timeline_text: str | None = Field(default=None, max_length=120)
    timeline_months: float | None = Field(default=None, ge=0, le=120)
    urgency: Urgency = "unknown"
    missing_info: list[str] = Field(default_factory=list, max_length=10)
    key_details: list[str] = Field(default_factory=list, max_length=10)
    summary: str = Field(default="", max_length=600)
    next_action: str | None = Field(default=None, max_length=200)
    field_confidence: FieldConfidence = Field(default_factory=FieldConfidence)
    confidence: float = Field(default=0.0, ge=0, le=1)

    @field_validator(
        "location",
        "preferred_area",
        "property_type",
        "size",
        "requirements",
        "timeline_text",
        "currency",
        "next_action",
        mode="before",
    )
    @classmethod
    def blank_to_none(cls, value: object) -> object:
        """Models often answer "" or "unknown" instead of null."""
        if isinstance(value, str):
            cleaned = value.strip()
            if cleaned.lower() in {"", "unknown", "none", "null", "n/a", "not specified"}:
                return None
            return cleaned
        return value

    @field_validator("currency")
    @classmethod
    def upper_currency(cls, value: str | None) -> str | None:
        return value.upper() if value else value

    @field_validator("missing_info", "key_details", mode="before")
    @classmethod
    def clean_list(cls, value: object) -> object:
        if isinstance(value, list):
            return [str(item).strip()[:100] for item in value if str(item).strip()][:10]
        return value

    @field_validator("intent", mode="before")
    @classmethod
    def normalize_intent(cls, value: object) -> object:
        if value is None:
            return "unknown"
        if isinstance(value, str):
            cleaned = value.strip().lower()
            aliases = {
                "purchase": "buy",
                "buying": "buy",
                "renting": "rent",
                "investment": "invest",
            }
            cleaned = aliases.get(cleaned, cleaned)
            return cleaned if cleaned in _INTENTS else "unknown"
        return value

    @field_validator("urgency", mode="before")
    @classmethod
    def normalize_urgency(cls, value: object) -> object:
        if value is None:
            return "unknown"
        if isinstance(value, str):
            cleaned = value.strip().lower()
            return cleaned if cleaned in _URGENCIES else "unknown"
        return value

    @model_validator(mode="after")
    def fill_missing_field_confidence(self) -> "QualificationExtraction":
        """Small models sometimes leave out `field_confidence` entirely (all zeros)
        while giving an overall confidence. Then each field that has a value gets
        the overall confidence, instead of being treated as "not found"."""
        fc = self.field_confidence
        if self.confidence > 0 and not any(
            (fc.intent, fc.budget, fc.location, fc.timeline, fc.property_type)
        ):
            present = {
                "intent": self.intent != "unknown",
                "budget": self.budget_amount is not None,
                "location": bool(self.location),
                "timeline": self.timeline_months is not None or bool(self.timeline_text),
                "property_type": bool(self.property_type),
            }
            for name, has_value in present.items():
                if has_value:
                    setattr(fc, name, self.confidence)
        return self


def require_all_fields(schema: dict[str, Any]) -> None:
    """Mark every property as required, so Ollama's structured output always
    includes it (null is still allowed where the field is optional)."""
    properties = schema.get("properties")
    if isinstance(properties, dict):
        schema["required"] = list(properties)
    for definition in schema.get("$defs", {}).values():
        require_all_fields(definition)


def qualification_json_schema() -> dict[str, Any]:
    """The JSON schema sent to Ollama's `format` option."""
    schema = QualificationExtraction.model_json_schema()
    require_all_fields(schema)
    return schema
