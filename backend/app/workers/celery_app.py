"""Celery: Relay's background worker system.

Why it exists: some work is slow (AI qualification can take 10-30 seconds on your
CPU) or must happen later (a reminder tomorrow at 9:00). The API must not make
the user wait for that. Instead the API puts a small "job" message into Redis,
and a separate Celery *worker* process picks it up and does the work.

- Broker = Redis: the mailbox where jobs wait.
- Worker  = `celery ... worker`: takes jobs from the mailbox and runs them.
- Beat    = `celery ... beat`: a clock that adds scheduled jobs (from Phase 3 on).

Two queues are prepared now:
- "default": emails, notifications, workflow steps.
- "ai":      AI tasks, run one at a time because they use the whole CPU.
"""

from celery import Celery
from kombu import Queue

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "relay",
    broker=settings.broker_url,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    # Tasks are acknowledged only after they finish, so a crash mid-task means the
    # job is delivered again instead of lost. (Tasks must therefore be idempotent:
    # safe to run twice. Explained in docs/LEARNING_GUIDE.md.)
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_default_queue="default",
    task_queues=(Queue("default"), Queue("ai")),
    task_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    broker_connection_retry_on_startup=True,
    # Results of Relay jobs are stored in PostgreSQL by the code itself, not here.
    task_ignore_result=True,
    beat_schedule={},  # scheduled jobs are added from Phase 3 onwards
)
