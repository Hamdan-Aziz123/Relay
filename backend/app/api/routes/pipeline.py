"""CRM pipeline board, stage moves, and pipeline settings (Phase 4)."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.deps import DbSession, MemberContext, require
from app.schemas.leads import PipelineOut, Priority
from app.schemas.pipeline import (
    BoardFilters,
    BoardResponse,
    BoardSort,
    ColumnPage,
    PipelineAdmin,
    PipelineCreate,
    PipelineUpdate,
    ReopenRequest,
    StageCreate,
    StageMove,
    StageMoveResult,
    StageOrder,
    StageUpdate,
)
from app.services import pipeline_service

router = APIRouter(tags=["pipeline"])

Viewer = Annotated[MemberContext, Depends(require("leads.view"))]
Admin = Annotated[MemberContext, Depends(require("org.settings"))]


def board_filters(
    q: Annotated[str | None, Query(max_length=100)] = None,
    owner: Annotated[list[str] | None, Query(description="Membership ids, or 'unassigned'")] = None,
    priority: Annotated[list[Priority] | None, Query()] = None,
    created_from: date | None = None,
) -> BoardFilters:
    return BoardFilters(q=q, owner=owner or [], priority=priority or [], created_from=created_from)


Filters = Annotated[BoardFilters, Depends(board_filters)]


@router.get("/pipeline", response_model=BoardResponse, summary="The pipeline board")
def get_board(
    member: Viewer,
    db: DbSession,
    filters: Filters,
    pipeline_id: uuid.UUID | None = None,
    sort: BoardSort = "last_activity",
) -> BoardResponse:
    return pipeline_service.board(db, member, pipeline_id, filters, sort)


@router.get("/pipeline/columns/{stage_id}", response_model=ColumnPage, summary="Load more cards")
def get_column_page(
    stage_id: uuid.UUID,
    member: Viewer,
    db: DbSession,
    filters: Filters,
    sort: BoardSort = "last_activity",
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> ColumnPage:
    return pipeline_service.column_page(db, member, stage_id, filters, sort, offset, limit)


@router.patch(
    "/leads/{lead_id}/stage", response_model=StageMoveResult, summary="Move a lead to a stage"
)
def move_lead(
    lead_id: uuid.UUID, body: StageMove, member: Viewer, db: DbSession
) -> StageMoveResult:
    return pipeline_service.move(db, member, lead_id, body)


@router.post(
    "/leads/{lead_id}/reopen", response_model=StageMoveResult, summary="Reopen a Won or Lost lead"
)
def reopen_lead(
    lead_id: uuid.UUID, body: ReopenRequest, member: Viewer, db: DbSession
) -> StageMoveResult:
    return pipeline_service.reopen(db, member, lead_id, body)


# ---------------------------------------------------------------- settings (Owner/Admin)


@router.get(
    "/pipelines/manage", response_model=list[PipelineAdmin], summary="Pipelines with lead counts"
)
def manage_pipelines(member: Admin, db: DbSession) -> list[PipelineAdmin]:
    return pipeline_service.admin_list(db, member)


@router.post("/pipelines", response_model=PipelineOut, status_code=status.HTTP_201_CREATED)
def create_pipeline(body: PipelineCreate, member: Admin, db: DbSession) -> PipelineOut:
    return pipeline_service.pipeline_out(pipeline_service.create_pipeline(db, member, body.name))


@router.patch("/pipelines/{pipeline_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_pipeline(
    pipeline_id: uuid.UUID, body: PipelineUpdate, member: Admin, db: DbSession
) -> Response:
    pipeline_service.update_pipeline(db, member, pipeline_id, body.name, bool(body.is_default))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/pipelines/{pipeline_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_pipeline(pipeline_id: uuid.UUID, member: Admin, db: DbSession) -> Response:
    pipeline_service.delete_pipeline(db, member, pipeline_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/pipelines/{pipeline_id}/stages", status_code=status.HTTP_204_NO_CONTENT)
def add_stage(pipeline_id: uuid.UUID, body: StageCreate, member: Admin, db: DbSession) -> Response:
    pipeline_service.add_stage(db, member, pipeline_id, body.name, body.color)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/pipelines/{pipeline_id}/stage-order", status_code=status.HTTP_204_NO_CONTENT)
def reorder_stages(
    pipeline_id: uuid.UUID, body: StageOrder, member: Admin, db: DbSession
) -> Response:
    pipeline_service.reorder_stages(db, member, pipeline_id, body.stage_ids)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/pipeline-stages/{stage_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_stage(stage_id: uuid.UUID, body: StageUpdate, member: Admin, db: DbSession) -> Response:
    pipeline_service.update_stage(db, member, stage_id, body.name, body.color)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/pipeline-stages/{stage_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_stage(stage_id: uuid.UUID, member: Admin, db: DbSession) -> Response:
    pipeline_service.delete_stage(db, member, stage_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
