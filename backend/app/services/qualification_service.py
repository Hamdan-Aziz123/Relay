"""What the API needs around AI qualification: results for a lead, Re-analyze,
the AI activity list, the settings preview, and the Ollama connection check."""

import time
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.client import AIError, AIInvalidOutputError, get_provider
from app.ai.qualification import AISettings, evaluate, extract
from app.ai.scoring import merged_rules, merged_weights
from app.core.context import MemberContext
from app.core.errors import AppError
from app.core.rate_limit import RateLimiter
from app.models import AITask, Lead, LeadQualification
from app.schemas.ai import (
    AIStatusResponse,
    AITaskOut,
    AITestResponse,
    LeadQualificationResponse,
    ModelInfoOut,
    PreviewRequest,
    PreviewResponse,
    QualificationOut,
    QueuedTask,
    ScoreFactorOut,
)
from app.services import ai_config_service, ai_task_service, lead_service

PREVIEW_LIMIT_PER_MINUTE = 6


def _task_out(task: AITask, entity_name: str | None = None) -> AITaskOut:
    return AITaskOut(
        id=task.id,
        type=task.type,
        entity_type=task.entity_type,
        entity_id=task.entity_id,
        entity_name=entity_name,
        status=task.status,  # type: ignore[arg-type]
        trigger=task.trigger,
        attempts=task.attempts,
        model=task.model,
        prompt_version=task.prompt_version,
        error_code=task.error_code,
        error_message=task.error_message,
        duration_ms=task.duration_ms,
        queued_at=task.queued_at,
        started_at=task.started_at,
        finished_at=task.finished_at,
    )


def _factors(breakdown: dict[str, Any]) -> list[ScoreFactorOut]:
    return [ScoreFactorOut(**f) for f in breakdown.get("factors", [])]


def _qualification_out(q: LeadQualification) -> QualificationOut:
    return QualificationOut(
        id=q.id,
        status=q.status,  # type: ignore[arg-type]
        score=q.score,
        priority=q.priority,  # type: ignore[arg-type]
        confidence=float(q.confidence),
        extracted=q.extracted,
        field_confidences={k: float(v) for k, v in q.field_confidences.items()},
        factors=_factors(q.score_breakdown),
        summary=q.summary,
        missing_info=list(q.missing_info),
        next_action=q.next_action,
        review_reasons=list(q.review_reasons),
        model=q.model,
        prompt_version=q.prompt_version,
        duration_ms=q.duration_ms,
        created_at=q.created_at,
    )


def lead_qualification(
    db: Session, member: MemberContext, lead_id: uuid.UUID
) -> LeadQualificationResponse:
    lead = lead_service.get_lead(db, member, lead_id)
    history = list(
        db.scalars(
            select(LeadQualification)
            .where(LeadQualification.lead_id == lead.id)
            .order_by(LeadQualification.created_at.desc())
            .limit(10)
        )
    )
    task = db.scalar(
        select(AITask)
        .where(AITask.entity_id == lead.id, AITask.type == "qualification")
        .order_by(AITask.created_at.desc())
        .limit(1)
    )
    return LeadQualificationResponse(
        lead_id=lead.id,
        qualification_status=lead.qualification_status,
        latest=_qualification_out(history[0]) if history else None,
        history=[_qualification_out(q) for q in history],
        task=_task_out(task) if task else None,
        can_reanalyze=lead_service.lead_permissions(member, lead).can_edit,
    )


def reanalyze(db: Session, member: MemberContext, lead_id: uuid.UUID) -> QueuedTask:
    lead = lead_service.get_lead(db, member, lead_id)
    if not lead_service.lead_permissions(member, lead).can_edit:
        raise AppError("PERMISSION_DENIED", "You don't have permission to do this.", 403)
    if not ai_task_service.should_auto_qualify(db, lead):
        raise AppError(
            "NOTHING_TO_ANALYZE",
            "This lead has no inquiry or details for the AI to read yet. "
            "Add the interest, budget or requirements first.",
            422,
        )
    task = ai_task_service.queue_qualification(
        db, lead, trigger="manual", requested_by_membership_id=member.membership.id
    )
    db.commit()
    return QueuedTask(task_id=task.id, status=task.status)  # type: ignore[arg-type]


def list_tasks(
    db: Session,
    member: MemberContext,
    entity_id: uuid.UUID | None,
    limit: int,
    task_type: str | None = None,
    status: str | None = None,
) -> list[AITaskOut]:
    query = select(AITask).where(AITask.organization_id == member.organization.id)
    if entity_id is not None:
        query = query.where(AITask.entity_id == entity_id)
    if task_type:
        query = query.where(AITask.type == task_type)
    if status:
        query = query.where(AITask.status == status)
    tasks = list(db.scalars(query.order_by(AITask.created_at.desc()).limit(limit)))
    lead_ids = {t.entity_id for t in tasks if t.entity_type == "lead"}
    names: dict[uuid.UUID, str] = {}
    if lead_ids:
        for lead_id, full_name in db.execute(
            select(Lead.id, Lead.full_name).where(Lead.id.in_(lead_ids))
        ):
            names[lead_id] = full_name
    return [_task_out(t, names.get(t.entity_id)) for t in tasks]


def _settings(db: Session, member: MemberContext) -> AISettings:
    return AISettings.from_config(ai_config_service.get_or_create(db, member.organization))


def preview(
    db: Session, member: MemberContext, body: PreviewRequest, limiter: RateLimiter
) -> PreviewResponse:
    key = f"ai-preview:{member.organization.id}"
    if limiter.increment(key, 60).count > PREVIEW_LIMIT_PER_MINUTE:
        raise AppError("RATE_LIMITED", "Too many previews. Wait a minute and try again.", 429)
    settings = _settings(db, member)
    db.commit()  # don't hold a transaction open while the model thinks
    if body.qualification_instructions is not None:
        settings.instructions = body.qualification_instructions
    if body.required_fields is not None:
        settings.required_fields = list(body.required_fields)
    if body.scoring_weights is not None:
        settings.weights = merged_weights(body.scoring_weights)
    if body.confidence_threshold is not None:
        settings.threshold = body.confidence_threshold
    settings.rules = merged_rules(settings.rules)
    try:
        extraction, result, _version = extract(
            get_provider(settings.provider), settings, body.sample
        )
    except AIInvalidOutputError as exc:
        raise AppError(exc.code, "The model's answer wasn't usable. Try again.", 502) from exc
    except AIError as exc:
        raise AppError(exc.code, exc.message, 503) from exc
    # The sample has no contact details; assume both, as a typical form inquiry has.
    evaluation = evaluate(extraction, settings, has_email=True, has_phone=True)
    return PreviewResponse(
        status=evaluation.status,  # type: ignore[arg-type]
        score=evaluation.score.score,
        priority=evaluation.score.priority,
        confidence=round(extraction.confidence, 2),
        extracted=extraction.model_dump(exclude={"field_confidence", "confidence"}),
        factors=_factors(evaluation.score.breakdown()),
        missing_info=extraction.missing_info,
        review_reasons=evaluation.review_reasons,
        summary=extraction.summary,
        model=result.model,
        provider=result.provider,
        duration_ms=result.duration_ms,
    )


def status(db: Session, member: MemberContext) -> AIStatusResponse:
    settings = _settings(db, member)
    db.commit()
    provider_status = get_provider(settings.provider).status()
    names = {m.name for m in provider_status.models}
    installed = (
        settings.provider == "rules"
        or settings.model in names
        or (f"{settings.model}:latest" in names)
    )
    message = provider_status.message
    if provider_status.available and not installed:
        message = (
            f"The model '{settings.model}' isn't downloaded. Run: ollama pull {settings.model}"
        )
    return AIStatusResponse(
        available=provider_status.available,
        provider=provider_status.provider,
        configured_model=settings.model,
        model_installed=installed,
        models=[ModelInfoOut(**m.__dict__) for m in provider_status.models],
        error_code=provider_status.error_code,
        message=message,
    )


def test_connection(db: Session, member: MemberContext, limiter: RateLimiter) -> AITestResponse:
    if limiter.increment(f"ai-test:{member.organization.id}", 60).count > PREVIEW_LIMIT_PER_MINUTE:
        raise AppError("RATE_LIMITED", "Too many tests. Wait a minute and try again.", 429)
    settings = _settings(db, member)
    db.commit()
    started = time.monotonic()
    try:
        extract(
            get_provider(settings.provider),
            settings,
            "I want to buy a 2-bedroom apartment in Lahore. My budget is 2 crore. "
            "I want to move within 3 months.",
        )
    except AIError as exc:
        return AITestResponse(
            ok=False,
            provider=settings.provider,
            model=settings.model,
            error_code=exc.code,
            message=exc.message,
        )
    return AITestResponse(
        ok=True,
        provider=settings.provider,
        model=settings.model,
        duration_ms=int((time.monotonic() - started) * 1000),
    )
