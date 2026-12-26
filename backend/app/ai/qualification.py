"""Lead qualification, start to finish (master prompt §6.11).

    event "lead.created" → dispatcher queues an AI task → worker calls
    process_qualification_task():
      1. load the task, lead and the organization's AI settings
      2. build the prompt (customer text fenced off as data)
      3. call the model (Ollama) with the JSON schema
      4. check the answer with Pydantic (one corrective retry if it doesn't fit)
      5. business checks in Python: confidence, required fields
      6. score with the organization's weights (scoring.py)
      7. save the result, update the lead, log an activity, emit an event
      8. record how the task ended (succeeded / needs_review / failed)

Failures are never silently dropped: every outcome is written to `ai_tasks`,
and the lead shows it. Logs never contain the customer's message.
"""

import hashlib
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.client import (
    AIError,
    AIInvalidOutputError,
    AIProvider,
    Message,
    ProviderResult,
    get_provider,
)
from app.ai.prompts import build_qualification_prompt, correction_message
from app.ai.schemas import QualificationExtraction, qualification_json_schema
from app.ai.scoring import ScoreResult, compute_score
from app.core.database import SessionLocal
from app.core.tenancy import system_context, use_organization
from app.models import AIAgentConfig, AITask, Inquiry, Lead, LeadQualification, Organization
from app.services import activity_service, ai_config_service, event_service

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
FINAL_STATUSES = {"succeeded", "needs_review", "failed"}
_REQUIRED_LABELS = {
    "intent": "intent",
    "budget": "budget",
    "location": "location",
    "timeline": "timeline",
    "property_type": "property type",
    "contact_phone": "contact phone",
}


@dataclass
class AISettings:
    """The parts of the AI Agent settings that qualification needs."""

    business_name: str
    business_description: str
    industry: str
    services: list[str]
    instructions: str
    required_fields: list[str]
    weights: dict[str, Any]
    rules: dict[str, Any]
    threshold: float
    provider: str
    model: str
    temperature: float
    timeout_s: int

    @classmethod
    def from_config(cls, config: AIAgentConfig) -> "AISettings":
        return cls(
            business_name=config.business_name,
            business_description=config.business_description,
            industry=config.industry,
            services=list(config.business_services),
            instructions=config.qualification_instructions,
            required_fields=list(config.required_fields),
            weights=dict(config.scoring_weights),
            rules=dict(config.priority_rules),
            threshold=float(config.confidence_threshold),
            provider=config.provider,
            model=config.model,
            temperature=float(config.temperature),
            timeout_s=config.timeout_s,
        )


@dataclass
class Evaluation:
    extraction: QualificationExtraction
    score: ScoreResult
    status: str  # completed | needs_review
    review_reasons: list[str]


# ---------------------------------------------------------------- building blocks


def customer_text_for(db: Session, lead: Lead) -> str:
    """What the customer told us: the latest inquiries (or the lead's own fields).

    Names, emails and phone numbers are left out: the model doesn't need them.
    """
    inquiries = list(
        db.scalars(
            select(Inquiry)
            .where(Inquiry.lead_id == lead.id)
            .order_by(Inquiry.created_at.desc())
            .limit(3)
        )
    )
    blocks: list[str] = []
    for inquiry in reversed(inquiries):
        lines = [
            f"{label}: {value}"
            for label, value in (
                ("Interested in", inquiry.interest),
                ("Budget", inquiry.budget_text),
                ("Location", inquiry.location),
                ("Timeline", inquiry.timeline_text),
                ("Message", inquiry.message),
            )
            if value and value.strip()
        ]
        if lines:
            blocks.append("\n".join(lines))
    if not blocks:
        lines = [
            f"{label}: {value}"
            for label, value in (
                ("Interested in", lead.interest),
                ("Budget", lead.budget_text),
                ("Location", lead.location),
                ("Timeline", lead.timeline_text),
                ("Requirements", lead.requirements),
            )
            if value and value.strip()
        ]
        if lines:
            blocks.append("\n".join(lines))
    return "\n\n---\n\n".join(blocks)


def extract(
    provider: AIProvider, settings: AISettings, customer_text: str
) -> tuple[QualificationExtraction, ProviderResult, str]:
    """Ask the model; validate; one corrective retry if the answer doesn't fit."""
    prompt = build_qualification_prompt(
        customer_text=customer_text,
        business_name=settings.business_name,
        business_description=settings.business_description,
        industry=settings.industry,
        services=settings.services,
        instructions=settings.instructions,
    )
    schema = qualification_json_schema()
    messages = [Message("system", prompt.system), Message("user", prompt.user)]

    def call() -> ProviderResult:
        return provider.generate_structured(
            messages,
            schema,
            model=settings.model,
            timeout_s=settings.timeout_s,
            temperature=settings.temperature,
        )

    problem: str
    raw: str | None = None
    try:
        result = call()
        return QualificationExtraction.model_validate(result.data), result, prompt.version
    except AIInvalidOutputError as exc:
        problem, raw = exc.message, exc.raw_output
    except ValidationError as exc:
        problem = f"{exc.error_count()} field(s) invalid"
        raw = result.raw_output

    messages = [
        *messages,
        Message("assistant", (raw or "")[:2000]),
        Message("user", correction_message(problem)),
    ]
    try:
        result = call()
        return QualificationExtraction.model_validate(result.data), result, prompt.version
    except ValidationError as exc:
        raise AIInvalidOutputError(
            "The model's answer didn't match the expected format twice.",
            raw_output=result.raw_output,
        ) from exc


def _has_required(field: str, x: QualificationExtraction, lead_phone: bool) -> bool:
    fc = x.field_confidence
    checks = {
        "intent": x.intent != "unknown" and fc.intent >= 0.5,
        "budget": x.budget_amount is not None and fc.budget >= 0.5,
        "location": bool(x.location) and fc.location >= 0.5,
        "timeline": (x.timeline_months is not None or bool(x.timeline_text)) and fc.timeline >= 0.5,
        "property_type": bool(x.property_type) and fc.property_type >= 0.5,
        "contact_phone": lead_phone,
    }
    return checks.get(field, True)


def evaluate(
    extraction: QualificationExtraction,
    settings: AISettings,
    *,
    has_email: bool,
    has_phone: bool,
) -> Evaluation:
    """Python's business checks and the score. The AI's answer is only input."""
    score = compute_score(
        extraction,
        has_email=has_email,
        has_phone=has_phone,
        weights=settings.weights,
        rules=settings.rules,
    )
    reasons: list[str] = []
    if extraction.confidence < settings.threshold:
        reasons.append(
            f"AI confidence {extraction.confidence:.2f} is below your threshold "
            f"{settings.threshold:.2f}"
        )
    missing = [
        _REQUIRED_LABELS.get(f, f)
        for f in settings.required_fields
        if not _has_required(f, extraction, has_phone)
    ]
    if missing:
        reasons.append("Missing required: " + ", ".join(missing))
    return Evaluation(
        extraction=extraction,
        score=score,
        status="needs_review" if reasons else "completed",
        review_reasons=reasons,
    )


def should_auto_qualify(db: Session, lead: Lead) -> bool:
    """Only leads that told us something are worth sending to the model."""
    return bool(customer_text_for(db, lead).strip())


# ---------------------------------------------------------------- the worker job


def _now() -> datetime:
    return datetime.now(UTC)


def _sanitize(message: str) -> str:
    return message.replace("\n", " ")[:500]


def _finish(task: AITask, status: str, started: datetime) -> None:
    finished = _now()
    task.status = status
    task.finished_at = finished
    if task.duration_ms is None:
        task.duration_ms = int((finished - started).total_seconds() * 1000)


def _notify_review(db: Session, lead: Lead, title: str, body: str) -> None:
    if lead.owner_membership_id:
        event_service.notify(
            db,
            organization_id=lead.organization_id,
            recipient_membership_id=lead.owner_membership_id,
            notification_type="lead.needs_review",
            title=title,
            body=body,
            link=f"/leads/{lead.id}",
        )
    else:
        event_service.notify_permission_holders(
            db,
            organization_id=lead.organization_id,
            permission="leads.edit",
            notification_type="lead.needs_review",
            title=title,
            body=body,
            link=f"/leads/{lead.id}",
        )


def _fill_empty_lead_fields(lead: Lead, x: QualificationExtraction) -> list[str]:
    """Like deduplication: fill empty fields only, never overwrite what people typed."""
    filled: list[str] = []
    fc = x.field_confidence
    if lead.budget_amount is None and x.budget_amount is not None and fc.budget >= 0.5:
        lead.budget_amount = Decimal(str(round(x.budget_amount, 2)))
        if x.currency and len(x.currency) == 3:
            lead.budget_currency = x.currency
        filled.append("budget")
    if not lead.location and x.location and fc.location >= 0.5:
        lead.location = x.location if not x.preferred_area else f"{x.location} · {x.preferred_area}"
        filled.append("location")
    if not lead.timeline_text and x.timeline_text and fc.timeline >= 0.5:
        lead.timeline_text = x.timeline_text
        filled.append("timeline")
    if not lead.requirements and x.requirements:
        lead.requirements = x.requirements
        filled.append("requirements")
    return filled


def _save_result(
    db: Session,
    task: AITask,
    lead: Lead,
    evaluation: Evaluation,
    result: ProviderResult,
    prompt_version: str,
) -> None:
    x = evaluation.extraction
    previous = db.scalar(
        select(LeadQualification)
        .where(LeadQualification.lead_id == lead.id)
        .order_by(LeadQualification.created_at.desc())
        .limit(1)
    )
    qualification = LeadQualification(
        organization_id=lead.organization_id,
        lead_id=lead.id,
        ai_task_id=task.id,
        status=evaluation.status,
        extracted=x.model_dump(exclude={"field_confidence", "confidence"}),
        field_confidences=x.field_confidence.model_dump(),
        confidence=Decimal(str(round(x.confidence, 2))),
        score=evaluation.score.score,
        score_breakdown=evaluation.score.breakdown(),
        priority=evaluation.score.priority,
        summary=x.summary,
        missing_info=x.missing_info,
        next_action=x.next_action,
        review_reasons=evaluation.review_reasons,
        model=result.model,
        prompt_version=prompt_version,
        duration_ms=result.duration_ms,
        created_at=_now(),
    )
    db.add(qualification)

    lead.score = evaluation.score.score
    lead.qualification_status = evaluation.status
    # Priority: set it unless a person has changed it since the last AI result.
    if lead.priority is None or (previous is not None and lead.priority == previous.priority):
        lead.priority = evaluation.score.priority
    filled = _fill_empty_lead_fields(lead, x)

    summary = (
        f"AI qualification completed · score {evaluation.score.score} "
        f"({evaluation.score.priority.title()})"
        if evaluation.status == "completed"
        else f"AI qualification needs review · score {evaluation.score.score}"
    )
    activity_service.record(
        db,
        lead,
        activity_type="ai_qualified" if evaluation.status == "completed" else "ai_needs_review",
        summary=summary,
        actor_type="ai",
        details={
            "score": evaluation.score.score,
            "priority": evaluation.score.priority,
            "confidence": round(x.confidence, 2),
            "review_reasons": evaluation.review_reasons,
            "filled_fields": filled,
            "model": result.model,
        },
    )
    event_service.emit(
        db,
        lead.organization_id,
        "lead.qualified" if evaluation.status == "completed" else "lead.needs_review",
        {"lead_id": str(lead.id), "score": evaluation.score.score, "task_id": str(task.id)},
    )
    if evaluation.status == "needs_review":
        _notify_review(
            db,
            lead,
            f"Check AI result for {lead.full_name}",
            "; ".join(evaluation.review_reasons)[:200],
        )

    task.parsed_output = x.model_dump()
    task.raw_output = result.raw_output[:4000]
    task.duration_ms = result.duration_ms
    task.error_code = None
    task.error_message = None


def process_qualification_task(
    task_id: Any, provider: AIProvider | None = None, max_attempts: int = MAX_ATTEMPTS
) -> str:
    """Run one qualification task. Returns the new status, or "retry".

    Safe to run twice: a finished task is left alone.
    """
    task_id = uuid.UUID(str(task_id))
    with SessionLocal() as db:
        with system_context(db):
            task = db.get(AITask, task_id)
        if task is None or task.status in FINAL_STATUSES:
            return task.status if task else "missing"
        use_organization(db, task.organization_id)
        lead = db.get(Lead, task.entity_id)
        organization = db.get(Organization, task.organization_id)
        started = _now()
        if lead is None or organization is None:
            task.status = "failed"
            task.error_code = "LEAD_NOT_FOUND"
            task.error_message = "The lead no longer exists."
            task.finished_at = started
            db.commit()
            return "failed"

        settings = AISettings.from_config(ai_config_service.get_or_create(db, organization))
        task.status = "running"
        task.attempts += 1
        task.started_at = started
        task.provider = settings.provider
        task.model = settings.model
        lead.qualification_status = "processing"
        db.commit()

        text = customer_text_for(db, lead)
        task.input_hash = hashlib.sha256(text.encode()).hexdigest()
        try:
            chosen = provider or get_provider(settings.provider)
            extraction, result, prompt_version = extract(chosen, settings, text)
        except AIInvalidOutputError as exc:
            task.raw_output = (exc.raw_output or "")[:4000] or None
            task.error_code = exc.code
            task.error_message = _sanitize(exc.message)
            _finish(task, "needs_review", started)
            lead.qualification_status = "needs_review"
            activity_service.record(
                db,
                lead,
                activity_type="ai_needs_review",
                summary="AI couldn't read this inquiry · please review it yourself",
                actor_type="ai",
                details={"error_code": exc.code},
            )
            _notify_review(
                db, lead, f"Check {lead.full_name} manually", "The AI's answer wasn't usable."
            )
            db.commit()
            return "needs_review"
        except AIError as exc:
            task.error_code = exc.code
            task.error_message = _sanitize(exc.message)
            if exc.retryable and task.attempts < max_attempts:
                task.status = "queued"
                lead.qualification_status = "pending"
                db.commit()
                return "retry"
            _finish(task, "failed", started)
            lead.qualification_status = "failed"
            activity_service.record(
                db,
                lead,
                activity_type="ai_failed",
                summary=f"AI qualification failed · {exc.message}"[:300],
                actor_type="system",
                details={"error_code": exc.code, "attempts": task.attempts},
                touch_lead=False,
            )
            db.commit()
            return "failed"
        except Exception:
            # Log the type only: the message could contain customer text.
            logger.exception("Unexpected error in AI qualification task %s", task.id)
            db.rollback()
            task = db.get(AITask, task_id)
            lead = db.get(Lead, task.entity_id) if task else None
            if task is not None:
                task.error_code = "AI_INTERNAL_ERROR"
                task.error_message = "Something went wrong inside Relay. Try Re-analyze."
                _finish(task, "failed", started)
            if lead is not None:
                lead.qualification_status = "failed"
            db.commit()
            return "failed"

        evaluation = evaluate(
            extraction,
            settings,
            has_email=bool(lead.email_normalized),
            has_phone=bool(lead.phone_e164),
        )
        _save_result(db, task, lead, evaluation, result, prompt_version)
        task.prompt_version = prompt_version
        _finish(task, "succeeded" if evaluation.status == "completed" else "needs_review", started)
        db.commit()
        logger.info(
            "AI qualification task %s finished: %s in %s ms",
            task.id,
            task.status,
            task.duration_ms,
        )
        return task.status
