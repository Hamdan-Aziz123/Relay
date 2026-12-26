"""Background tasks.

- `system.ping`: proves the API → Redis → worker path works (`make worker-ping`).
- `email.send`: delivers one of Relay's own emails through SMTP (Mailpit).
- `events.dispatch`: reads the outbox and starts the work events call for (every 5 s).
- `ai.qualify_lead`: runs one AI qualification (queue "ai", one at a time).
- `ai.generate_draft`, `ai.summarize_conversation`, `ai.analyze_sentiment`: inbox AI jobs.
- `email.send_outbound`: sends one approved customer email, exactly once.
- `calendar.send_reminders`: meeting reminders that are due (every minute).
- `workflows.execute_step`: runs one workflow step (Phase 8).
- `workflows.tick`: queues workflow steps that are due: retries, waits (every 15 s).
- `workflows.run_schedules`: starts scheduled workflows (every minute).
- `notifications.send_digests`: daily summary emails after 09:00 (checked every 15 min).
- `organizations.delete`: deletes an organization the Owner asked to delete (Phase 9).
- `leads.import`: imports the rows of an uploaded CSV file (Phase 10).
- `ai.sweep_stale`: re-queues AI tasks / emails whose worker disappeared (every 5 min).
"""

import logging
import smtplib
from typing import Any

from app.ai.inbox_tasks import process_draft_task, process_sentiment_task, process_summary_task
from app.ai.qualification import process_qualification_task
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.tenancy import system_context
from app.integrations.email.message import EmailMessage
from app.integrations.email.smtp import send_via_smtp
from app.services import (
    ai_task_service,
    calendar_service,
    lead_import_service,
    notification_service,
    organization_admin_service,
)
from app.services.draft_service import deliver_outbound
from app.workers.celery_app import celery_app
from app.workflows import engine as workflow_engine

logger = logging.getLogger(__name__)


@celery_app.task(name="system.ping")
def ping() -> str:
    logger.info("system.ping task received")
    return "pong"


@celery_app.task(
    name="email.send",
    autoretry_for=(smtplib.SMTPException, OSError),
    retry_backoff=True,  # wait 1 s, 2 s, 4 s, ... between attempts
    retry_kwargs={"max_retries": 5},
)
def send_email_task(payload: dict[str, object]) -> None:
    # Sending the same email twice is harmless (the worst case is a duplicate
    # invitation email), so a retry after a crash is acceptable.
    send_via_smtp(EmailMessage.from_dict(payload), get_settings())


@celery_app.task(name="events.dispatch")
def dispatch_events() -> int:
    with SessionLocal() as db:
        return ai_task_service.dispatch_events(db)


@celery_app.task(name="ai.qualify_lead", bind=True, max_retries=5)
def qualify_lead(self: Any, task_id: str) -> str:
    status = process_qualification_task(task_id)
    if status == "retry":
        # Ollama was down or too slow: wait 15 s, 30 s, 60 s ... and try again.
        raise self.retry(countdown=min(300, 15 * 2**self.request.retries))
    return status


def _ai_job(self: Any, processor: Any, task_id: str) -> str:
    status = str(processor(task_id))
    if status == "retry":
        raise self.retry(countdown=min(300, 15 * 2**self.request.retries))
    return status


@celery_app.task(name="ai.generate_draft", bind=True, max_retries=5)
def generate_draft(self: Any, task_id: str) -> str:
    return _ai_job(self, process_draft_task, task_id)


@celery_app.task(name="ai.summarize_conversation", bind=True, max_retries=5)
def summarize_conversation(self: Any, task_id: str) -> str:
    return _ai_job(self, process_summary_task, task_id)


@celery_app.task(name="ai.analyze_sentiment", bind=True, max_retries=5)
def analyze_sentiment(self: Any, task_id: str) -> str:
    return _ai_job(self, process_sentiment_task, task_id)


@celery_app.task(name="email.send_outbound", bind=True, max_retries=5)
def send_outbound(self: Any, outbound_id: str) -> str:
    # deliver_outbound sends at most once (idempotency key + "sending" guard).
    status = deliver_outbound(outbound_id)
    if status == "retry":
        raise self.retry(countdown=min(300, 10 * 2**self.request.retries))
    return status


@celery_app.task(name="calendar.send_reminders")
def send_meeting_reminders() -> int:
    with SessionLocal() as db:
        return calendar_service.send_due_reminders(db)


@celery_app.task(name="ai.sweep_stale")
def sweep_stale_ai_tasks() -> int:
    with SessionLocal() as db:
        count = ai_task_service.sweep_stale_tasks(db)
        return count + lead_import_service.resume_stuck(db)


@celery_app.task(name="workflows.execute_step")
def execute_workflow_step(step_id: str) -> str:
    return workflow_engine.execute_step(step_id)


@celery_app.task(name="workflows.tick")
def workflow_tick() -> int:
    with SessionLocal() as db, system_context(db):
        return workflow_engine.tick(db)


@celery_app.task(name="workflows.run_schedules")
def run_workflow_schedules() -> int:
    with SessionLocal() as db, system_context(db):
        return workflow_engine.run_schedules(db)


@celery_app.task(name="notifications.send_digests")
def send_notification_digests() -> int:
    with SessionLocal() as db, system_context(db):
        return notification_service.send_digests(db)


@celery_app.task(name="organizations.delete")
def delete_organization_task(organization_id: str) -> bool:
    return organization_admin_service.delete_organization(organization_id)


@celery_app.task(name="leads.import")
def run_lead_import_task(import_id: str) -> str:
    return lead_import_service.run_import(import_id)
