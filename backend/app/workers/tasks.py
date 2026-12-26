"""Background tasks.

- `system.ping`: proves the API → Redis → worker path works (`make worker-ping`).
- `email.send`: delivers one of Relay's own emails through SMTP (Mailpit).
"""

import logging
import smtplib

from app.core.config import get_settings
from app.integrations.email.message import EmailMessage
from app.integrations.email.smtp import send_via_smtp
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
