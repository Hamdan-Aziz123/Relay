"""Background tasks.

- `system.ping`: proves the API → Redis → worker path works (`make worker-ping`).
- `email.send`: delivers one of Relay's own emails through SMTP (Mailpit).
- `events.dispatch`: reads the outbox and starts the work events call for (every 5 s).
- `ai.qualify_lead`: runs one AI qualification (queue "ai", one at a time).
- `ai.sweep_stale`: re-queues AI tasks whose worker disappeared (every 5 min).
"""

import logging
import smtplib
from typing import Any

from app.ai.qualification import process_qualification_task
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.integrations.email.message import EmailMessage
from app.integrations.email.smtp import send_via_smtp
from app.services import ai_task_service
from app.workers.celery_app import celery_app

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


@celery_app.task(name="ai.sweep_stale")
def sweep_stale_ai_tasks() -> int:
    with SessionLocal() as db:
        return ai_task_service.sweep_stale_tasks(db)
