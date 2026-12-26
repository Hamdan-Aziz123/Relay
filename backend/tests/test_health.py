"""Tests for the health endpoints and the overall-status rules."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.services import health_service
from app.services.health_service import Check, build_health_report


def ok_check(_: Settings) -> str:
    return "Connected"


def failing_check(_: Settings) -> str:
    raise ConnectionError("password=secret host=10.0.0.5")  # must never leak


def fake_checks(*, down: set[str] | None = None) -> list[Check]:
    down = down or set()
    spec = [
        ("postgres", "PostgreSQL", True),
        ("redis", "Redis", True),
        ("celery_worker", "Celery worker", False),
        ("ollama", "Ollama (local AI)", False),
        ("mailpit", "Mailpit (test email)", False),
    ]
    return [
        Check(name, label, required, failing_check if name in down else ok_check)  # type: ignore[arg-type]
        for name, label, required in spec
    ]


def test_liveness_returns_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app"] == "Relay"
    assert body["environment"] == "test"


def test_dependencies_all_ok(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(health_service, "CHECKS", fake_checks())
    response = client.get("/api/v1/health/dependencies")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert [dep["name"] for dep in body["dependencies"]] == [
        "postgres",
        "redis",
        "celery_worker",
        "ollama",
        "mailpit",
    ]
    assert all(dep["status"] == "ok" for dep in body["dependencies"])


def test_optional_service_down_is_degraded(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(health_service, "CHECKS", fake_checks(down={"ollama"}))
    response = client.get("/api/v1/health/dependencies")
    assert response.status_code == 200
    assert response.json()["status"] == "degraded"


def test_required_service_down_returns_503(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(health_service, "CHECKS", fake_checks(down={"postgres"}))
    response = client.get("/api/v1/health/dependencies")
    assert response.status_code == 503
    assert response.json()["status"] == "down"


def test_failure_details_never_leak_internals() -> None:
    report = build_health_report(get_settings(), fake_checks(down={"redis"}))
    redis_status = next(dep for dep in report.dependencies if dep.name == "redis")
    assert redis_status.status == "down"
    assert "secret" not in redis_status.detail
    assert "10.0.0.5" not in redis_status.detail
    assert redis_status.latency_ms is not None
