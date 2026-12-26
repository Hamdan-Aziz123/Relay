"""Health endpoints.

GET /api/v1/health               — "Is the API process alive?" Always fast, no
                                   database call. Used by Docker's healthcheck.
GET /api/v1/health/dependencies  — "Can the API reach everything it needs?"
                                   Returns 503 when a required service is down,
                                   so monitoring tools notice.

These two endpoints are public on purpose (no login) and reveal no secrets.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.core.config import Settings, get_settings
from app.schemas.health import HealthReport, LivenessResponse
from app.services.health_service import build_health_report

router = APIRouter(prefix="/health", tags=["health"])

SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.get("", response_model=LivenessResponse, summary="API liveness")
def liveness(settings: SettingsDep) -> LivenessResponse:
    return LivenessResponse(
        app=settings.app_name, version=settings.app_version, environment=settings.app_env
    )


@router.get(
    "/dependencies",
    response_model=HealthReport,
    summary="Status of PostgreSQL, Redis, Celery worker, Ollama and Mailpit",
    responses={503: {"model": HealthReport, "description": "A required service is down"}},
)
def dependencies(response: Response, settings: SettingsDep) -> HealthReport:
    # A plain `def` (not `async def`): FastAPI runs it in a worker thread, so the
    # blocking network checks don't pause other requests.
    report = build_health_report(settings)
    if report.status == "down":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return report
