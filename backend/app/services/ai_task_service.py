"""Creating AI tasks and turning outbox events into them.

- `queue_qualification`: one lead → one queued task (never two at once, thanks
  to a unique index), handed to the worker after the transaction commits.
- `dispatch_events`: the outbox dispatcher. Celery Beat runs it every 5
  seconds, and it is also triggered right after a new lead is saved. It reads
  unprocessed events and starts the work they call for. In Phase 8 it will
  start automation workflows too.
"""

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.qualification import should_auto_qualify
from app.core.database import run_after_commit
from app.core.tenancy import system_context
from app.models import (
    AITask,
    Conversation,
    EmailDraft,
    Event,
    Lead,
    Message,
    Organization,
    OutboundEmail,
)
from app.services import ai_config_service
from app.workers import queue

logger = logging.getLogger(__name__)

STALE_RUNNING = timedelta(minutes=10)
STALE_QUEUED = timedelta(minutes=15)


def open_task(db: Session, lead_id: uuid.UUID) -> AITask | None:
    return db.scalar(
        select(AITask).where(
            AITask.entity_id == lead_id,
            AITask.type == "qualification",
            AITask.status.in_(("queued", "running")),
        )
    )


def queue_qualification(
    db: Session,
    lead: Lead,
    *,
    trigger: str,
    requested_by_membership_id: uuid.UUID | None = None,
) -> AITask:
    existing = open_task(db, lead.id)
    if existing is not None:
        return existing
    task = AITask(
        organization_id=lead.organization_id,
        type="qualification",
        entity_type="lead",
        entity_id=lead.id,
        status="queued",
        trigger=trigger,
        requested_by_membership_id=requested_by_membership_id,
        queued_at=datetime.now(UTC),
    )
    db.add(task)
    lead.qualification_status = "pending"
    db.flush()
    task_id = str(task.id)
    run_after_commit(db, lambda: queue.enqueue_qualification(task_id))
    return task


CELERY_NAMES = {
    "summary": "ai.summarize_conversation",
    "sentiment": "ai.analyze_sentiment",
}


def queue_task(
    db: Session,
    *,
    organization_id: uuid.UUID,
    task_type: str,
    entity_type: str,
    entity_id: uuid.UUID,
    trigger: str,
    requested_by_membership_id: uuid.UUID | None = None,
) -> AITask:
    """Queue a summary or sentiment job (one open job per item at a time)."""
    existing = db.scalar(
        select(AITask).where(
            AITask.entity_id == entity_id,
            AITask.type == task_type,
            AITask.status.in_(("queued", "running")),
        )
    )
    if existing is not None:
        return existing
    task = AITask(
        organization_id=organization_id,
        type=task_type,
        entity_type=entity_type,
        entity_id=entity_id,
        status="queued",
        trigger=trigger,
        requested_by_membership_id=requested_by_membership_id,
        queued_at=datetime.now(UTC),
    )
    db.add(task)
    db.flush()
    task_id, name = str(task.id), CELERY_NAMES[task_type]
    run_after_commit(db, lambda: queue.enqueue_ai(name, task_id))
    return task


def dispatch_events(db: Session, limit: int = 50) -> int:
    """Process waiting outbox events. Returns how many were handled."""
    handled = 0
    with system_context(db):
        events = list(
            db.scalars(
                select(Event)
                .where(Event.dispatched_at.is_(None))
                .order_by(Event.created_at)
                .limit(limit)
                .with_for_update(skip_locked=True)  # two dispatchers never take the same event
            )
        )
        for event in events:
            event.attempts += 1
            if event.type == "lead.created":
                _on_lead_created(db, event)
            elif event.type == "message.received":
                _on_message_received(db, event)
            _start_workflows(db, event)
            event.dispatched_at = datetime.now(UTC)
            handled += 1
        db.commit()
    return handled


def _start_workflows(db: Session, event: Event) -> None:
    """Phase 8: start the active workflows whose trigger matches this event."""
    from app.workflows import engine  # lazy: the engine imports this module's services

    try:
        with db.begin_nested():
            engine.on_event(db, event)
    except Exception:
        # One broken workflow must not block the outbox; the error is logged.
        logger.exception("Starting workflows for event %s failed", event.id)


def _on_lead_created(db: Session, event: Event) -> None:
    lead_id = event.payload.get("lead_id")
    if not lead_id:
        return
    lead = db.scalar(
        select(Lead).where(
            Lead.id == uuid.UUID(str(lead_id)), Lead.organization_id == event.organization_id
        )
    )
    organization = db.get(Organization, event.organization_id)
    if lead is None or organization is None:
        return
    config = ai_config_service.get_or_create(db, organization)
    skipped_by_import = bool(event.payload.get("bulk_import")) and not event.payload.get(
        "qualify_with_ai"
    )
    if skipped_by_import or not config.auto_qualify_new_leads or not should_auto_qualify(db, lead):
        if lead.qualification_status == "pending":
            lead.qualification_status = "not_started"  # don't show "Waiting" forever
        return
    queue_qualification(db, lead, trigger="lead.created")


def _requeue_callback(task: AITask) -> Callable[[], None]:
    task_id = str(task.id)
    if task.type == "qualification":
        return lambda: queue.enqueue_qualification(task_id)
    name = {"draft": "ai.generate_draft", **CELERY_NAMES}.get(task.type, "ai.generate_draft")
    return lambda: queue.enqueue_ai(name, task_id)


def _on_message_received(db: Session, event: Event) -> None:
    message_id = event.payload.get("message_id")
    organization = db.get(Organization, event.organization_id)
    if not message_id or organization is None:
        return
    config = ai_config_service.get_or_create(db, organization)
    if config.analyze_sentiment:
        queue_task(
            db,
            organization_id=event.organization_id,
            task_type="sentiment",
            entity_type="message",
            entity_id=uuid.UUID(str(message_id)),
            trigger="message.received",
        )
    conversation_id = event.payload.get("conversation_id")
    if config.auto_summary_after and conversation_id:
        _maybe_auto_summary(db, event, uuid.UUID(str(conversation_id)), config.auto_summary_after)


def _maybe_auto_summary(db: Session, event: Event, conversation_id: uuid.UUID, every: int) -> None:
    """Phase 10: summarize once a conversation has `every` new messages since the last summary."""
    conversation = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.organization_id == event.organization_id,
        )
    )
    if conversation is None:
        return
    query = (
        select(func.count())
        .select_from(Message)
        .where(
            Message.conversation_id == conversation.id,
            Message.direction.in_(("inbound", "outbound")),
        )
    )
    if conversation.summary_updated_at is not None:
        query = query.where(Message.created_at > conversation.summary_updated_at)
    if int(db.scalar(query) or 0) < every:
        return
    queue_task(
        db,
        organization_id=event.organization_id,
        task_type="summary",
        entity_type="conversation",
        entity_id=conversation.id,
        trigger="auto",
    )


def sweep_stale_tasks(db: Session) -> int:
    """Re-queue AI tasks whose worker vanished (crash, restart). Returns the count."""
    now = datetime.now(UTC)
    count = 0
    with system_context(db):
        stuck = list(
            db.scalars(
                select(AITask)
                .where(
                    ((AITask.status == "running") & (AITask.started_at < now - STALE_RUNNING))
                    | ((AITask.status == "queued") & (AITask.updated_at < now - STALE_QUEUED))
                )
                .with_for_update(skip_locked=True)
            )
        )
        for task in stuck:
            count += 1
            if task.attempts >= 3:
                task.status = "failed"
                task.error_code = "AI_TASK_STUCK"
                task.error_message = "The worker stopped before finishing. Try Re-analyze."
                task.finished_at = now
                if task.type == "qualification":
                    lead = db.get(Lead, task.entity_id)
                    if lead is not None:
                        lead.qualification_status = "failed"
                elif task.type == "draft":
                    draft = db.get(EmailDraft, task.entity_id)
                    if draft is not None and draft.status == "generating":
                        draft.status = "failed"
                        draft.error_message = "The AI stopped before finishing. Try again."
            else:
                task.status = "queued"
                run_after_commit(db, _requeue_callback(task))
        # Approved emails whose job was lost (e.g. Redis restarted) are queued again.
        # Same row, same idempotency key: it can still only be sent once.
        for outbound in db.scalars(
            select(OutboundEmail)
            .where(OutboundEmail.status == "queued", OutboundEmail.updated_at < now - STALE_QUEUED)
            .with_for_update(skip_locked=True)
        ):
            count += 1
            outbound.updated_at = now
            outbound_id = str(outbound.id)
            run_after_commit(
                db, lambda outbound_id=outbound_id: queue.enqueue_outbound(outbound_id)
            )
        db.commit()
    if count:
        logger.warning("Re-queued or failed %s stuck AI task(s) / email(s)", count)
    return count
