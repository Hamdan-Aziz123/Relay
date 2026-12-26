"""Condition checks: pure Python, no eval.

A condition node holds 1-5 rules and a match mode:

    {"match": "all", "rules": [{"field": "score", "operator": "gte", "value": 60}]}

Each rule is True, False or *missing* (the lead has no value for that field, e.g.
no budget yet). The node then follows one of three branches:

- yes      the rules pass
- no       they don't
- missing  a value needed to decide is missing → usually "manual review".
           If nothing is connected to "missing", the run follows "no".
"""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Conversation, Lead, LeadQualification
from app.workflows.context import StepContext, StepResult
from app.workflows.registry import FieldSpec, NodeConfig, NodeType, register

FieldKind = Literal["number", "select", "text", "boolean"]

PRIORITIES = (("low", "Low"), ("medium", "Medium"), ("high", "High"))
INTENTS = (
    ("buy", "Buy"),
    ("rent", "Rent"),
    ("invest", "Invest"),
    ("sell", "Sell"),
    ("service", "Service"),
)
SENTIMENTS = (("positive", "Positive"), ("neutral", "Neutral"), ("negative", "Negative"))
SOURCES = (
    ("website_form", "Website"),
    ("manual", "Manual entry"),
    ("referral", "Referral"),
    ("email", "Email"),
    ("social_media", "Social Media"),
    ("campaign", "Campaign"),
    ("phone_call", "Phone call"),
    ("import", "Import"),
    ("other", "Other"),
)
STAGE_KINDS = (("open", "Open"), ("won", "Won"), ("lost", "Lost"))

# field → (label, kind, options)
FIELDS: dict[str, tuple[str, FieldKind, tuple[tuple[str, str], ...]]] = {
    "score": ("Lead score", "number", ()),
    "priority": ("Priority", "select", PRIORITIES),
    "budget": ("Budget (PKR)", "number", ()),
    "intent": ("Intent", "select", INTENTS),
    "stage_kind": ("Stage type", "select", STAGE_KINDS),
    "stage": ("Stage", "select", ()),  # options come from the org's pipeline
    "location": ("City / area", "text", ()),
    "source": ("Source", "select", SOURCES),
    "sentiment": ("Latest sentiment", "select", SENTIMENTS),
    "days_since_contact": ("Days since last contact", "number", ()),
    "has_email": ("Has email", "boolean", ()),
    "has_phone": ("Has phone", "boolean", ()),
    "has_budget": ("Has budget", "boolean", ()),
    "has_location": ("Has city / area", "boolean", ()),
    "has_timeline": ("Has timeline", "boolean", ()),
}

OPERATORS: dict[FieldKind, tuple[str, ...]] = {
    "number": ("eq", "ne", "gt", "gte", "lt", "lte"),
    "select": ("eq", "ne", "in", "not_in"),
    "text": ("eq", "contains", "not_contains"),
    "boolean": ("is_true", "is_false"),
}
OPERATOR_LABELS = {
    "eq": "is",
    "ne": "is not",
    "gt": ">",
    "gte": "≥",
    "lt": "<",
    "lte": "≤",
    "in": "is one of",
    "not_in": "is not one of",
    "contains": "contains",
    "not_contains": "does not contain",
    "is_true": "is yes",
    "is_false": "is no",
}


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: str
    operator: str
    value: Any = None

    @model_validator(mode="after")
    def check(self) -> "Rule":
        if self.field not in FIELDS:
            raise ValueError(f"Unknown field “{self.field}”")
        _, kind, _ = FIELDS[self.field]
        if self.operator not in OPERATORS[kind]:
            raise ValueError(
                f"“{OPERATOR_LABELS.get(self.operator, self.operator)}” can't be used here"
            )
        if kind == "boolean":
            self.value = None
            return self
        if self.operator in ("in", "not_in"):
            if not isinstance(self.value, list) or not self.value:
                raise ValueError("Pick at least one value")
            self.value = [str(v) for v in self.value][:20]
        elif kind == "number":
            if isinstance(self.value, bool) or not isinstance(self.value, int | float):
                try:
                    self.value = float(str(self.value))
                except ValueError as exc:
                    raise ValueError("Enter a number") from exc
        else:
            text = str(self.value or "").strip()
            if not text:
                raise ValueError("Enter a value")
            self.value = text[:120]
        return self


class ConditionConfig(NodeConfig):
    match: Literal["all", "any"] = "all"
    rules: list[Rule] = Field(default_factory=list, max_length=5)

    @field_validator("rules")
    @classmethod
    def at_least_one(cls, rules: list[Rule]) -> list[Rule]:
        if not rules:
            raise ValueError("Add at least one rule")
        return rules


# ---------------------------------------------------------------- pure evaluation

Outcome = Literal["yes", "no", "missing"]


def _number(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


def check_rule(rule: Rule, facts: dict[str, Any]) -> bool | None:
    """True / False, or None when the fact is missing."""
    _, kind, _ = FIELDS[rule.field]
    value = facts.get(rule.field)
    if kind == "boolean":
        return bool(value) if rule.operator == "is_true" else not bool(value)
    if value is None or value == "":
        return None
    op = rule.operator
    if kind == "number":
        left, right = _number(value), float(rule.value)
        assert left is not None  # noqa: S101 - None handled above
        return {
            "eq": left == right,
            "ne": left != right,
            "gt": left > right,
            "gte": left >= right,
            "lt": left < right,
            "lte": left <= right,
        }[op]
    text = str(value).strip().lower()
    if op == "in":
        return text in {str(v).lower() for v in rule.value}
    if op == "not_in":
        return text not in {str(v).lower() for v in rule.value}
    target = str(rule.value).strip().lower()
    if op == "eq":
        return text == target
    if op == "ne":
        return text != target
    if op == "contains":
        return target in text
    return target not in text  # not_contains


def evaluate(
    config: ConditionConfig, facts: dict[str, Any]
) -> tuple[Outcome, list[dict[str, Any]]]:
    results = [check_rule(rule, facts) for rule in config.rules]
    detail = [
        {
            "field": rule.field,
            "operator": rule.operator,
            "expected": rule.value,
            "actual": facts.get(rule.field),
            "result": "missing" if result is None else ("pass" if result else "fail"),
        }
        for rule, result in zip(config.rules, results, strict=True)
    ]
    if config.match == "all":
        if any(r is False for r in results):
            return "no", detail
        if any(r is None for r in results):
            return "missing", detail
        return "yes", detail
    if any(r is True for r in results):
        return "yes", detail
    if any(r is None for r in results):
        return "missing", detail
    return "no", detail


# ---------------------------------------------------------------- facts from the database


def lead_facts(db: Session, lead: Lead, now: datetime) -> dict[str, Any]:
    qualification = db.scalar(
        select(LeadQualification)
        .where(LeadQualification.lead_id == lead.id)
        .order_by(LeadQualification.created_at.desc())
        .limit(1)
    )
    intent = (qualification.extracted or {}).get("intent") if qualification else None
    sentiment = db.scalar(
        select(Conversation.sentiment_latest)
        .where(Conversation.lead_id == lead.id, Conversation.sentiment_latest.is_not(None))
        .order_by(Conversation.last_message_at.desc())
        .limit(1)
    )
    last_contact = lead.last_contacted_at or lead.created_at
    return {
        "score": lead.score,
        "priority": lead.priority,
        "budget": float(lead.budget_amount) if lead.budget_amount is not None else None,
        "intent": None if intent in (None, "unknown") else intent,
        "stage_kind": lead.stage.kind if lead.stage else None,
        "stage": str(lead.stage_id),
        "location": lead.location,
        "source": lead.source,
        "sentiment": sentiment,
        "days_since_contact": max(0, (now - last_contact).days) if last_contact else None,
        "has_email": bool(lead.email),
        "has_phone": bool(lead.phone),
        "has_budget": lead.budget_amount is not None or bool(lead.budget_text),
        "has_location": bool(lead.location),
        "has_timeline": bool(lead.timeline_text),
    }


def run_condition(ctx: StepContext, config: ConditionConfig) -> StepResult:
    lead = ctx.require_lead()
    facts = lead_facts(ctx.db, lead, ctx.now)
    outcome, detail = evaluate(config, facts)
    return StepResult(output={"result": outcome, "rules": detail}, handle=outcome)


register(
    NodeType(
        key="condition.check",
        kind="condition",
        label="If / else",
        description="Check the lead (score, budget, priority …) and branch Yes / No / Missing.",
        group="Conditions",
        config_model=ConditionConfig,
        fields=(
            FieldSpec(
                "match",
                "Match",
                "select",
                options=(("all", "All rules"), ("any", "Any rule")),
            ),
            FieldSpec("rules", "Rules", "rules", required=True),
        ),
        handles=("yes", "no", "missing"),
        handler=run_condition,
        extra={
            "fields": {
                key: {"label": label, "kind": kind, "options": [list(o) for o in options]}
                for key, (label, kind, options) in FIELDS.items()
            },
            "operators": {k: list(v) for k, v in OPERATORS.items()},
            "operator_labels": OPERATOR_LABELS,
        },
    )
)
