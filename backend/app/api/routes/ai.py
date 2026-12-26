"""AI qualification and AI Agent settings (Phase 5)."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import DbSession, LimiterDep, MemberContext, require
from app.schemas.ai import (
    AIAgentConfigOut,
    AIAgentConfigUpdate,
    AIStatusResponse,
    AITaskOut,
    AITestResponse,
    LeadQualificationResponse,
    PreviewRequest,
    PreviewResponse,
    QueuedTask,
)
from app.services import ai_config_service, qualification_service

router = APIRouter(tags=["ai"])

Viewer = Annotated[MemberContext, Depends(require("leads.view"))]
Configurer = Annotated[MemberContext, Depends(require("ai_agent.configure"))]


@router.get(
    "/leads/{lead_id}/qualification",
    response_model=LeadQualificationResponse,
    summary="Latest AI qualification, history and task status",
)
def get_qualification(
    lead_id: uuid.UUID, member: Viewer, db: DbSession
) -> LeadQualificationResponse:
    return qualification_service.lead_qualification(db, member, lead_id)


@router.post(
    "/leads/{lead_id}/qualify",
    response_model=QueuedTask,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Re-analyze: queue a new AI qualification",
)
def qualify(lead_id: uuid.UUID, member: Viewer, db: DbSession) -> QueuedTask:
    return qualification_service.reanalyze(db, member, lead_id)


@router.get("/ai/tasks", response_model=list[AITaskOut], summary="Recent AI operations")
def list_tasks(
    member: Configurer,
    db: DbSession,
    entity_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    task_type: Annotated[
        Literal["qualification", "draft", "summary", "sentiment"] | None, Query(alias="type")
    ] = None,
    status: Literal["queued", "running", "succeeded", "needs_review", "failed"] | None = None,
) -> list[AITaskOut]:
    return qualification_service.list_tasks(db, member, entity_id, limit, task_type, status)


@router.get("/ai-agent/config", response_model=AIAgentConfigOut)
def get_config(member: Configurer, db: DbSession) -> AIAgentConfigOut:
    config = ai_config_service.get_or_create(db, member.organization)
    db.commit()
    return ai_config_service.to_out(config)


@router.patch("/ai-agent/config", response_model=AIAgentConfigOut)
def update_config(body: AIAgentConfigUpdate, member: Configurer, db: DbSession) -> AIAgentConfigOut:
    config = ai_config_service.update(db, member, body)
    db.commit()
    db.refresh(config)
    return ai_config_service.to_out(config)


@router.post(
    "/ai/qualification/preview",
    response_model=PreviewResponse,
    summary="Try the qualification settings on a sample inquiry (nothing is saved)",
)
def preview(
    body: PreviewRequest, member: Configurer, db: DbSession, limiter: LimiterDep
) -> PreviewResponse:
    return qualification_service.preview(db, member, body, limiter)


@router.get("/integrations/ai/status", response_model=AIStatusResponse)
def ai_status(member: Configurer, db: DbSession) -> AIStatusResponse:
    return qualification_service.status(db, member)


@router.post("/integrations/ai/test", response_model=AITestResponse)
def ai_test(member: Configurer, db: DbSession, limiter: LimiterDep) -> AITestResponse:
    return qualification_service.test_connection(db, member, limiter)
