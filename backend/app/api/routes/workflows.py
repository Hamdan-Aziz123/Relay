"""Automations: workflows, runs, approvals, assignment groups (Phase 8)."""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.deps import DbSession, MemberContext, require
from app.schemas.workflows import (
    DecisionIn,
    DevFlags,
    DevFlagsUpdate,
    GroupIn,
    GroupOut,
    RunDetail,
    RunPage,
    RunStatus,
    TestRunIn,
    WorkflowCreate,
    WorkflowDetail,
    WorkflowItem,
    WorkflowStats,
    WorkflowUpdate,
)
from app.services import workflow_service

router = APIRouter(tags=["automations"])

Viewer = Annotated[MemberContext, Depends(require("workflows.view_runs"))]
Manager = Annotated[MemberContext, Depends(require("workflows.manage"))]
Retrier = Annotated[MemberContext, Depends(require("workflows.retry"))]
Integrations = Annotated[MemberContext, Depends(require("integrations.manage"))]
Admin = Annotated[MemberContext, Depends(require("org.settings"))]


@router.get("/workflows/stats", response_model=WorkflowStats)
def get_stats(member: Viewer, db: DbSession) -> WorkflowStats:
    return workflow_service.stats(db, member)


@router.get("/workflows/node-types", summary="Every step type and its settings")
def get_node_types(member: Viewer) -> list[dict[str, Any]]:
    return workflow_service.node_types()


@router.get("/workflow-templates", summary="Ready-made workflows")
def get_templates(member: Viewer) -> list[dict[str, Any]]:
    return workflow_service.template_list()


@router.get("/workflows", response_model=list[WorkflowItem])
def list_workflows(
    member: Viewer,
    db: DbSession,
    tab: Literal["all", "active", "draft", "paused", "failed"] = "all",
) -> list[WorkflowItem]:
    return workflow_service.list_workflows(db, member, tab)


@router.post("/workflows", response_model=WorkflowDetail, status_code=status.HTTP_201_CREATED)
def create_workflow(body: WorkflowCreate, member: Manager, db: DbSession) -> WorkflowDetail:
    workflow = workflow_service.create(db, member, body)
    return workflow_service.detail(db, member, workflow.id)


@router.get("/workflows/{workflow_id}", response_model=WorkflowDetail)
def get_workflow(workflow_id: uuid.UUID, member: Viewer, db: DbSession) -> WorkflowDetail:
    return workflow_service.detail(db, member, workflow_id)


@router.patch("/workflows/{workflow_id}", response_model=WorkflowDetail)
def update_workflow(
    workflow_id: uuid.UUID, body: WorkflowUpdate, member: Manager, db: DbSession
) -> WorkflowDetail:
    workflow_service.update(db, member, workflow_id, body)
    return workflow_service.detail(db, member, workflow_id)


@router.post("/workflows/{workflow_id}/activate", response_model=WorkflowDetail)
def activate_workflow(workflow_id: uuid.UUID, member: Manager, db: DbSession) -> WorkflowDetail:
    workflow_service.activate(db, member, workflow_id)
    return workflow_service.detail(db, member, workflow_id)


@router.post("/workflows/{workflow_id}/deactivate", response_model=WorkflowDetail)
def deactivate_workflow(workflow_id: uuid.UUID, member: Manager, db: DbSession) -> WorkflowDetail:
    workflow_service.deactivate(db, member, workflow_id)
    return workflow_service.detail(db, member, workflow_id)


@router.post(
    "/workflows/{workflow_id}/duplicate",
    response_model=WorkflowDetail,
    status_code=status.HTTP_201_CREATED,
)
def duplicate_workflow(workflow_id: uuid.UUID, member: Manager, db: DbSession) -> WorkflowDetail:
    workflow = workflow_service.duplicate(db, member, workflow_id)
    return workflow_service.detail(db, member, workflow.id)


@router.delete("/workflows/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workflow(workflow_id: uuid.UUID, member: Manager, db: DbSession) -> Response:
    workflow_service.delete(db, member, workflow_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/workflows/{workflow_id}/test", response_model=RunDetail)
def test_workflow(
    workflow_id: uuid.UUID, body: TestRunIn, member: Manager, db: DbSession
) -> RunDetail:
    return workflow_service.test_run(db, member, workflow_id, body.lead_id)


@router.get("/workflow-runs", response_model=RunPage)
def list_runs(
    member: Viewer,
    db: DbSession,
    workflow_id: uuid.UUID | None = None,
    run_status: Annotated[RunStatus | None, Query(alias="status")] = None,
    lead_id: uuid.UUID | None = None,
    include_tests: bool = False,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
) -> RunPage:
    return workflow_service.list_runs(
        db,
        member,
        workflow_id=workflow_id,
        status=run_status,
        lead_id=lead_id,
        include_tests=include_tests,
        page=page,
    )


@router.get("/workflow-runs/{run_id}", response_model=RunDetail)
def get_run(run_id: uuid.UUID, member: Viewer, db: DbSession) -> RunDetail:
    return workflow_service.run_detail(db, member, run_id)


@router.post("/workflow-runs/{run_id}/retry", response_model=RunDetail)
def retry_run(run_id: uuid.UUID, member: Retrier, db: DbSession) -> RunDetail:
    return workflow_service.retry_run(db, member, run_id)


@router.post("/workflow-runs/{run_id}/cancel", response_model=RunDetail)
def cancel_run(run_id: uuid.UUID, member: Retrier, db: DbSession) -> RunDetail:
    return workflow_service.cancel_run(db, member, run_id)


@router.post("/workflow-runs/{run_id}/steps/{step_id}/decision", response_model=RunDetail)
def decide(
    run_id: uuid.UUID, step_id: uuid.UUID, body: DecisionIn, member: Viewer, db: DbSession
) -> RunDetail:
    return workflow_service.decide(db, member, run_id, step_id, body.decision, body.comment)


@router.get("/assignment-groups", response_model=list[GroupOut])
def list_groups(member: Viewer, db: DbSession) -> list[GroupOut]:
    return workflow_service.list_groups(db, member)


@router.post("/assignment-groups", response_model=GroupOut, status_code=status.HTTP_201_CREATED)
def create_group(body: GroupIn, member: Manager, db: DbSession) -> GroupOut:
    return workflow_service.save_group(db, member, body)


@router.put("/assignment-groups/{group_id}", response_model=GroupOut)
def update_group(group_id: uuid.UUID, body: GroupIn, member: Manager, db: DbSession) -> GroupOut:
    return workflow_service.save_group(db, member, body, group_id)


@router.delete("/assignment-groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_group(group_id: uuid.UUID, member: Manager, db: DbSession) -> Response:
    workflow_service.delete_group(db, member, group_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/integrations/dev-flags", response_model=DevFlags)
def get_dev_flags(member: Integrations) -> DevFlags:
    return workflow_service.dev_flags(member)


@router.patch("/integrations/dev-flags", response_model=DevFlags)
def update_dev_flags(body: DevFlagsUpdate, member: Admin, db: DbSession) -> DevFlags:
    return workflow_service.set_dev_flags(db, member, body.simulate_email_outage)
