"""AI Agent settings for an organization (AI Agent page).

One row per organization, created the first time it is needed, filled from the
organization's profile. Every saved change bumps `version` and is audited.
"""

from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.scoring import DEFAULT_PRIORITY_RULES, DEFAULT_WEIGHTS, merged_rules, merged_weights
from app.core.config import get_settings
from app.core.context import MemberContext
from app.core.errors import AppError
from app.models import AIAgentConfig, Organization
from app.schemas.ai import AIAgentConfigOut, AIAgentConfigUpdate
from app.services import audit_service

REQUIRED_FIELD_CHOICES: tuple[str, ...] = (
    "intent",
    "budget",
    "location",
    "timeline",
    "property_type",
    "contact_phone",
)
DEFAULT_INSTRUCTIONS = (
    "Identify whether the person wants to buy, sell or rent. Extract the budget in PKR "
    "(convert crore/lakh), city and preferred areas, property type, bedrooms and move-in "
    "timeline. Flag investors separately."
)


def get_or_create(db: Session, organization: Organization) -> AIAgentConfig:
    config = db.scalar(
        select(AIAgentConfig).where(AIAgentConfig.organization_id == organization.id)
    )
    if config is not None:
        return config
    settings = get_settings()
    config = AIAgentConfig(
        organization_id=organization.id,
        business_name=organization.name[:120],
        business_description=(organization.description or "")[:1000],
        industry=(organization.industry or "Real Estate").lower().replace(" ", "_"),
        default_language=organization.language or "en",
        business_services=[],
        qualification_instructions=DEFAULT_INSTRUCTIONS,
        required_fields=["intent", "budget", "location", "timeline"],
        scoring_weights=dict(DEFAULT_WEIGHTS),
        priority_rules=dict(DEFAULT_PRIORITY_RULES),
        provider=settings.ai_provider,
        model=settings.ai_default_model,
    )
    db.add(config)
    db.flush()
    return config


def to_out(config: AIAgentConfig) -> AIAgentConfigOut:
    return AIAgentConfigOut(
        agent_name=config.agent_name,
        business_name=config.business_name,
        business_description=config.business_description,
        industry=config.industry,
        default_language=config.default_language,
        business_services=list(config.business_services),
        qualification_instructions=config.qualification_instructions,
        required_fields=list(config.required_fields),
        scoring_weights=merged_weights(config.scoring_weights),
        priority_rules=merged_rules(config.priority_rules),
        confidence_threshold=float(config.confidence_threshold),
        provider=config.provider,  # type: ignore[arg-type]
        model=config.model,
        temperature=float(config.temperature),
        timeout_s=config.timeout_s,
        auto_qualify_new_leads=config.auto_qualify_new_leads,
        tone=config.tone,
        email_instructions=config.email_instructions,
        email_signature=config.email_signature,
        response_length=config.response_length,  # type: ignore[arg-type]
        require_email_approval=config.require_email_approval,
        agents_can_self_approve=config.agents_can_self_approve,
        analyze_sentiment=config.analyze_sentiment,
        auto_summary_after=config.auto_summary_after,
        version=config.version,
        updated_at=config.updated_at,
    )


def update(db: Session, member: MemberContext, body: AIAgentConfigUpdate) -> AIAgentConfig:
    config = get_or_create(db, member.organization)
    if body.version is not None and body.version != config.version:
        raise AppError(
            "VERSION_CONFLICT",
            "Someone else saved the AI Agent settings. Reload to see their changes.",
            409,
        )
    data = body.model_dump(exclude_unset=True, exclude={"version"})
    changed: list[str] = []
    for key, value in data.items():
        stored: Any = value
        if key in {"confidence_threshold", "temperature"}:
            stored = Decimal(str(value))
        if key == "scoring_weights":
            stored = dict(value)
        if key == "priority_rules":
            stored = {
                **merged_rules(config.priority_rules),
                **{k: v for k, v in value.items() if v is not None},
            }
            if stored["medium_min"] >= stored["high_min"]:
                raise AppError(
                    "VALIDATION_ERROR",
                    "Some fields are invalid.",
                    422,
                    fields={"priority_rules": "Medium must start below High."},
                )
            if stored["budget_min"] > stored["budget_max"]:
                raise AppError(
                    "VALIDATION_ERROR",
                    "Some fields are invalid.",
                    422,
                    fields={"priority_rules": "The lowest budget must be below the highest."},
                )
        if getattr(config, key) != stored:
            setattr(config, key, stored)
            changed.append(key)
    if changed:
        config.version += 1
        audit_service.record(
            db,
            organization_id=member.organization.id,
            actor_user_id=member.user.id,
            action="ai_agent.updated",
            entity_type="ai_agent_config",
            entity_id=config.id,
            details={"fields": changed},
        )
    db.flush()
    return config
