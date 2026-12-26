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
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.qualification import should_auto_qualify
from app.core.database import run_after_commit
from app.core.tenancy import system_context
from app.models import AITask, Event, Lead, Organization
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
            event.dispatched_at = datetime.now(UTC)
            handled += 1
        db.commit()
    return handled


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
    if not config.auto_qualify_new_leads or not should_auto_qualify(db, lead):
        if lead.qualification_status == "pending":
            lead.qualification_status = "not_started"  # don't show "Waiting" forever
        return
    queue_qualification(db, lead, trigger="lead.created")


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
                lead = db.get(Lead, task.entity_id)
                if lead is not None:
                    lead.qualification_status = "failed"
            else:
                task.status = "queued"
                task_id = str(task.id)
                run_after_commit(db, lambda task_id=task_id: queue.enqueue_qualification(task_id))
        db.commit()
    if count:
        logger.warning("Re-queued or failed %s stuck AI task(s)", count)
    return count
