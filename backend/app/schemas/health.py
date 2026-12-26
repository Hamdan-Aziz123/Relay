"""Response shapes for the health endpoints.

Pydantic models describe exactly what the API returns. FastAPI uses them to
validate the response and to generate the OpenAPI document, from which the
frontend's TypeScript types are generated (`make gen-api`).
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

DependencyName = Literal["postgres", "redis", "celery_worker", "ollama", "mailpit"]
DependencyState = Literal["ok", "down"]
OverallState = Literal["ok", "degraded", "down"]


class LivenessResponse(BaseModel):
    status: Literal["ok"] = "ok"
    app: str
    version: str
    environment: str


class DependencyStatus(BaseModel):
    name: DependencyName
    label: str = Field(description="Human-friendly name shown in the UI")
    status: DependencyState
    required: bool = Field(description="If a required service is down, Relay cannot work")
    latency_ms: int | None = None
    detail: str = Field(description="Short, safe explanation (no secrets, no stack traces)")


class HealthReport(BaseModel):
    status: OverallState
    checked_at: datetime
    version: str
    dependencies: list[DependencyStatus]
