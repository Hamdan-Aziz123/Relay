"""Integration tests: talk to the real Docker services.

Skipped by default. Run them with the stack up:  make test-integration
"""

import pytest

from app.core.config import get_settings
from app.services.health_service import build_health_report

pytestmark = pytest.mark.integration


def test_required_services_are_reachable() -> None:
    report = build_health_report(get_settings())
    statuses = {dep.name: dep.status for dep in report.dependencies}
    assert statuses["postgres"] == "ok"
    assert statuses["redis"] == "ok"
    assert statuses["mailpit"] == "ok"


def test_worker_answers_ping() -> None:
    report = build_health_report(get_settings())
    worker = next(dep for dep in report.dependencies if dep.name == "celery_worker")
    assert worker.status == "ok", worker.detail
