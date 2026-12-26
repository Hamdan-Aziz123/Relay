"""Putting jobs on the Celery queues, by name.

Business code calls these helpers (usually through `run_after_commit`) instead
of importing the task functions, so services never import worker code.
With AI_TASK_MODE=off (tests) nothing is sent; tests run the jobs directly.
"""

import logging

from app.core.config import get_settings
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def _enabled() -> bool:
    return get_settings().ai_task_mode == "celery"


def enqueue_qualification(task_id: str) -> None:
    if _enabled():
        celery_app.send_task("ai.qualify_lead", args=[task_id], queue="ai")


def enqueue_ai(task_name: str, task_id: str) -> None:
    """Draft / summary / sentiment jobs ("ai.generate_draft", ...) on the AI queue."""
    if _enabled():
        celery_app.send_task(task_name, args=[task_id], queue="ai")


def enqueue_outbound(outbound_id: str) -> None:
    """An approved customer email, on the default queue."""
    if _enabled():
        celery_app.send_task("email.send_outbound", args=[outbound_id], queue="default")


def enqueue_workflow_step(step_id: str) -> None:
    """One workflow step, on the default queue (Phase 8)."""
    if _enabled():
        celery_app.send_task("workflows.execute_step", args=[step_id], queue="default")


def enqueue_event_dispatch() -> None:
    if _enabled():
        celery_app.send_task("events.dispatch", queue="default")
