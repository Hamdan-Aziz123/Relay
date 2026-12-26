"""AI jobs for the inbox: reply drafts, conversation summaries, sentiment.

All three share one runner, so they handle failures the same way as
qualification: retry when Ollama is down or slow (3 attempts), one corrective
retry for a bad answer, and every outcome recorded in `ai_tasks`. The AI never
sends anything: a draft only becomes text a person can edit and approve.
"""

import hashlib
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.client import AIError, AIInvalidOutputError, AIProvider, ProviderResult, get_provider
from app.ai.inbox_schemas import ConversationSummary, EmailDraftOutput, SentimentResult
from app.ai.prompts import (
    ThreadMessage,
    build_draft_prompt,
    build_sentiment_prompt,
    build_summary_prompt,
)
from app.ai.structured import generate_validated
from app.core.database import SessionLocal
from app.core.tenancy import system_context, use_organization
from app.models import (
    AIAgentConfig,
    AITask,
    Conversation,
    EmailDraft,
    Lead,
    LeadQualification,
    Message,
    Organization,
    OrganizationMembership,
)
from app.services import ai_config_service

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
FINAL = {"succeeded", "needs_review", "failed"}


@dataclass
class Outcome:
    result: ProviderResult | None
    prompt_version: str | None
    raw: str | None = None


Handler = Callable[[Session, AITask, AIProvider, AIAgentConfig], Outcome]
FailHook = Callable[[Session, AITask, str], None]


def _now() -> datetime:
    return datetime.now(UTC)


def _thread(db: Session, conversation_id: uuid.UUID, limit: int) -> list[ThreadMessage]:
    rows = list(
        db.scalars(
            select(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.direction.in_(("inbound", "outbound")),
            )
            .order_by(Message.created_at.desc())
            .limit(limit)
        )
    )
    return [
        ThreadMessage(m.direction, m.body_text, m.created_at.strftime("%d %b %Y"))
        for m in reversed(rows)
    ]


def _run(task_id: object, provider: AIProvider | None, handler: Handler, on_fail: FailHook) -> str:
    task_uuid = uuid.UUID(str(task_id))
    with SessionLocal() as db:
        with system_context(db):
            task = db.get(AITask, task_uuid)
        if task is None or task.status in FINAL:
            return task.status if task else "missing"
        use_organization(db, task.organization_id)
        organization = db.get(Organization, task.organization_id)
        assert organization is not None  # noqa: S101 - task belongs to an organization
        config = ai_config_service.get_or_create(db, organization)
        started = _now()
        task.status = "running"
        task.attempts += 1
        task.started_at = started
        task.provider = config.provider
        task.model = config.model
        db.commit()

        def finish(t: AITask, status: str) -> None:
            finished = _now()
            t.status = status
            t.finished_at = finished
            if t.duration_ms is None:
                t.duration_ms = int((finished - started).total_seconds() * 1000)

        try:
            outcome = handler(db, task, provider or get_provider(config.provider), config)
        except AIInvalidOutputError as exc:
            task.error_code = exc.code
            task.error_message = exc.message[:500]
            task.raw_output = (exc.raw_output or "")[:4000] or None
            finish(task, "failed")
            on_fail(db, task, "The AI's answer wasn't usable. Try again or write it yourself.")
            db.commit()
            return "failed"
        except AIError as exc:
            task.error_code = exc.code
            task.error_message = exc.message[:500]
            if exc.retryable and task.attempts < MAX_ATTEMPTS:
                task.status = "queued"
                db.commit()
                return "retry"
            finish(task, "failed")
            on_fail(db, task, exc.message)
            db.commit()
            return "failed"
        except Exception:
            logger.exception("Unexpected error in AI task %s (%s)", task_uuid, task.type)
            db.rollback()
            task = db.get(AITask, task_uuid)
            if task is not None:
                task.error_code = "AI_INTERNAL_ERROR"
                task.error_message = "Something went wrong inside Relay."
                task.status = "failed"
                task.finished_at = _now()
                on_fail(db, task, "Something went wrong inside Relay. Try again.")
            db.commit()
            return "failed"

        if outcome.result is not None:
            task.raw_output = outcome.result.raw_output[:4000]
            task.duration_ms = outcome.result.duration_ms
            task.model = outcome.result.model
        task.prompt_version = outcome.prompt_version
        task.error_code = None
        task.error_message = None
        finish(task, "succeeded")
        db.commit()
        return "succeeded"


# ---------------------------------------------------------------- reply drafts


def _lead_facts(db: Session, lead: Lead) -> str:
    q = db.scalar(
        select(LeadQualification)
        .where(LeadQualification.lead_id == lead.id)
        .order_by(LeadQualification.created_at.desc())
        .limit(1)
    )
    facts = [
        f"Name: {lead.first_name}",
        f"Interested in: {lead.interest}" if lead.interest else None,
        f"Location: {lead.location}" if lead.location else None,
        f"Budget: {lead.budget_currency} {int(lead.budget_amount):,}"
        if lead.budget_amount is not None
        else None,
        f"Timeline: {lead.timeline_text}" if lead.timeline_text else None,
        f"Requirements: {lead.requirements}" if lead.requirements else None,
        f"AI summary: {q.summary}" if q and q.summary else None,
        f"Still unknown: {', '.join(q.missing_info)}" if q and q.missing_info else None,
    ]
    return "\n".join(f for f in facts if f)


def _draft_handler(
    db: Session, task: AITask, provider: AIProvider, config: AIAgentConfig
) -> Outcome:
    draft = db.get(EmailDraft, task.entity_id)
    if draft is None or draft.status != "generating":
        return Outcome(result=None, prompt_version=None)  # withdrawn meanwhile: nothing to do
    lead = db.get(Lead, draft.lead_id)
    assert lead is not None  # noqa: S101
    writer_id = lead.owner_membership_id or task.requested_by_membership_id
    writer = db.get(OrganizationMembership, writer_id) if writer_id else None
    salesperson = writer.user.full_name if writer else config.agent_name
    action = task.trigger.split(":", 1)[1] if task.trigger.startswith("refine:") else None
    prompt = build_draft_prompt(
        business_name=config.business_name,
        business_description=config.business_description,
        tone=config.tone,
        response_length=config.response_length,
        language=config.default_language,
        salesperson=salesperson,
        signature=config.email_signature or f"{salesperson}\n{config.business_name}",
        email_instructions=config.email_instructions,
        lead_facts=_lead_facts(db, lead),
        messages=_thread(db, draft.conversation_id, 10),
        instructions=draft.instructions,
        previous_draft=draft.body if action and draft.body else None,
        refine_action=action,
    )
    task.input_hash = hashlib.sha256(prompt.user.encode()).hexdigest()
    output, result = generate_validated(
        provider,
        EmailDraftOutput,
        prompt,
        model=config.model,
        timeout_s=config.timeout_s,
        temperature=max(float(config.temperature), 0.3),  # a little variety for writing
    )
    db.refresh(draft)
    if draft.status != "generating":
        return Outcome(result=result, prompt_version=prompt.version)  # cancelled while writing
    draft.subject = output.subject
    draft.body = output.body
    draft.assumptions = output.assumptions
    draft.needs_info = output.needs_info
    draft.edited = False
    draft.status = "draft"
    task.parsed_output = output.model_dump()
    return Outcome(result=result, prompt_version=prompt.version)


def _draft_failed(db: Session, task: AITask, message: str) -> None:
    draft = db.get(EmailDraft, task.entity_id)
    if draft is not None and draft.status == "generating":
        draft.status = "failed"
        draft.error_message = message[:500]


def process_draft_task(task_id: object, provider: AIProvider | None = None) -> str:
    return _run(task_id, provider, _draft_handler, _draft_failed)


# ---------------------------------------------------------------- summaries


def _summary_handler(
    db: Session, task: AITask, provider: AIProvider, config: AIAgentConfig
) -> Outcome:
    conversation = db.get(Conversation, task.entity_id)
    if conversation is None:
        return Outcome(result=None, prompt_version=None)
    prompt = build_summary_prompt(
        business_name=config.business_name, messages=_thread(db, conversation.id, 30)
    )
    output, result = generate_validated(
        provider,
        ConversationSummary,
        prompt,
        model=config.model,
        timeout_s=config.timeout_s,
        temperature=float(config.temperature),
    )
    conversation.summary = output.model_dump()
    conversation.summary_updated_at = _now()
    task.parsed_output = output.model_dump()
    return Outcome(result=result, prompt_version=prompt.version)


def _no_hook(db: Session, task: AITask, message: str) -> None:
    return None


def process_summary_task(task_id: object, provider: AIProvider | None = None) -> str:
    return _run(task_id, provider, _summary_handler, _no_hook)


# ---------------------------------------------------------------- sentiment


def _sentiment_handler(
    db: Session, task: AITask, provider: AIProvider, config: AIAgentConfig
) -> Outcome:
    message = db.get(Message, task.entity_id)
    if message is None or message.direction != "inbound":
        return Outcome(result=None, prompt_version=None)
    prompt = build_sentiment_prompt(message.body_text)
    output, result = generate_validated(
        provider,
        SentimentResult,
        prompt,
        model=config.model,
        timeout_s=config.timeout_s,
        temperature=float(config.temperature),
    )
    message.sentiment = output.label
    message.sentiment_confidence = Decimal(str(round(output.confidence, 2)))
    conversation = db.get(Conversation, message.conversation_id)
    if conversation is not None:
        newest = db.scalar(
            select(Message.id)
            .where(Message.conversation_id == conversation.id, Message.direction == "inbound")
            .order_by(Message.created_at.desc())
            .limit(1)
        )
        if newest == message.id:
            conversation.sentiment_latest = output.label
    task.parsed_output = output.model_dump()
    return Outcome(result=result, prompt_version=prompt.version)


def process_sentiment_task(task_id: object, provider: AIProvider | None = None) -> str:
    return _run(task_id, provider, _sentiment_handler, _no_hook)


PROCESSORS: dict[str, Callable[[object], str]] = {
    "draft": process_draft_task,
    "summary": process_summary_task,
    "sentiment": process_sentiment_task,
}
