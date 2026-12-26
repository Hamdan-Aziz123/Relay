"""Checks whether each service Relay depends on is reachable.

Used by the "System status" page now and by Settings → Workspace health later.

Each check:
- has a short timeout, so one slow service can't freeze the page,
- returns a short, safe message (never passwords, URLs with credentials or
  stack traces),
- runs in parallel with the others, so the whole report takes about as long as
  the slowest single check.

Overall status:
- "down"     → a *required* service (PostgreSQL, Redis) is unreachable.
- "degraded" → Relay can run, but something optional (worker, Ollama, Mailpit)
               is unreachable; features that need it will wait or fail clearly.
- "ok"       → everything answered.
"""

import logging
import smtplib
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
import redis
from sqlalchemy import text

from app.core.config import Settings
from app.core.database import engine
from app.schemas.health import (
    DependencyName,
    DependencyState,
    DependencyStatus,
    HealthReport,
    OverallState,
)
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Check:
    name: DependencyName
    label: str
    required: bool
    run: Callable[[Settings], str]  # returns a short success detail, raises on failure


def check_postgres(_: Settings) -> str:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return "Connected"


def check_redis(settings: Settings) -> str:
    timeout = settings.health_check_timeout_seconds
    client = redis.Redis.from_url(
        settings.redis_url, socket_timeout=timeout, socket_connect_timeout=timeout
    )
    try:
        client.ping()
    finally:
        client.close()
    return "Connected"


def check_celery_worker(settings: Settings) -> str:
    # Sends a "ping" through Redis; every running worker answers.
    replies = celery_app.control.ping(timeout=settings.health_check_timeout_seconds)
    if not replies:
        raise RuntimeError("No worker answered")
    count = len(replies)
    return f"{count} worker{'s' if count != 1 else ''} running"


def check_ollama(settings: Settings) -> str:
    response = httpx.get(
        f"{settings.ollama_base_url}/api/version",
        timeout=settings.health_check_timeout_seconds,
    )
    response.raise_for_status()
    version = response.json().get("version", "unknown")
    return f"Ollama {version} running"


def check_mailpit(settings: Settings) -> str:
    smtp = smtplib.SMTP(
        settings.smtp_host, settings.smtp_port, timeout=settings.health_check_timeout_seconds
    )
    try:
        smtp.noop()
    finally:
        smtp.quit()
    return "SMTP server accepting connections"


CHECKS: list[Check] = [
    Check("postgres", "PostgreSQL", True, check_postgres),
    Check("redis", "Redis", True, check_redis),
    Check("celery_worker", "Celery worker", False, check_celery_worker),
    Check("ollama", "Ollama (local AI)", False, check_ollama),
    Check("mailpit", "Mailpit (test email)", False, check_mailpit),
]

# Safe, beginner-friendly explanations for each failure. We do not send the raw
# exception text to the browser because it can contain hostnames or internals.
_DOWN_HINTS: dict[DependencyName, str] = {
    "postgres": "Not reachable. Is Docker running? Try `make up`.",
    "redis": "Not reachable. Is Docker running? Try `make up`.",
    "celery_worker": "No worker answered. Background jobs will wait until it starts (`make up`).",
    "ollama": "Not reachable. Open the Ollama app on your Mac. AI tasks will wait and retry.",
    "mailpit": "Not reachable. Emails can't be sent until it starts (`make up`).",
}


def _run_check(check: Check, settings: Settings) -> DependencyStatus:
    started = time.perf_counter()
    status: DependencyState
    try:
        detail = check.run(settings)
        status = "ok"
    except Exception as exc:  # any failure means "down"; details go to the log only
        logger.warning("Health check failed: %s (%s)", check.name, type(exc).__name__)
        detail = _DOWN_HINTS[check.name]
        status = "down"
    latency_ms = round((time.perf_counter() - started) * 1000)
    return DependencyStatus(
        name=check.name,
        label=check.label,
        status=status,
        required=check.required,
        latency_ms=latency_ms,
        detail=detail,
    )


def overall_status(dependencies: list[DependencyStatus]) -> OverallState:
    if any(dep.status == "down" and dep.required for dep in dependencies):
        return "down"
    if any(dep.status == "down" for dep in dependencies):
        return "degraded"
    return "ok"


def build_health_report(settings: Settings, checks: list[Check] | None = None) -> HealthReport:
    selected = CHECKS if checks is None else checks
    with ThreadPoolExecutor(max_workers=len(selected) or 1) as pool:
        results = list(pool.map(lambda check: _run_check(check, settings), selected))
    return HealthReport(
        status=overall_status(results),
        checked_at=datetime.now(UTC),
        version=settings.app_version,
        dependencies=results,
    )
