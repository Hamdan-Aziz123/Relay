"""Celery: Relay's background worker system.

Why it exists: some work is slow (AI qualification can take 10-30 seconds on your
CPU) or must happen later (a reminder tomorrow at 9:00). The API must not make
the user wait for that. Instead the API puts a small "job" message into Redis,
and a separate Celery *worker* process picks it up and does the work.

- Broker = Redis: the mailbox where jobs wait.
- Worker  = `celery ... worker`: takes jobs from the mailbox and runs them.
- Beat    = `celery ... beat`: a clock that adds scheduled jobs.

Two queues, each with its own worker container (docker-compose.yml):
- "default": emails, the event dispatcher, later workflow steps (worker).
- "ai":      AI tasks, run one at a time because they use the whole CPU (worker-ai).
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
    task_routes={"ai.*": {"queue": "ai"}},
    beat_schedule={
        # The outbox dispatcher. New leads also trigger it at once; this run
        # catches anything missed (e.g. Redis was restarting).
        "dispatch-events": {"task": "events.dispatch", "schedule": 5.0},
        "sweep-stale-ai-tasks": {"task": "ai.sweep_stale", "schedule": 300.0},
        "send-meeting-reminders": {"task": "calendar.send_reminders", "schedule": 60.0},
        # Phase 8: workflow steps that are due (retries, waits) and scheduled workflows.
        "workflow-tick": {"task": "workflows.tick", "schedule": 15.0},
        "workflow-schedules": {"task": "workflows.run_schedules", "schedule": 60.0},
        # Phase 9: daily notification summary emails (each person once a day after 09:00).
        "notification-digests": {"task": "notifications.send_digests", "schedule": 900.0},
    },
)
