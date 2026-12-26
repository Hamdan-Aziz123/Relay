"""Automations: workflows, versions, runs, approvals and retries (Phase 8).

Rules that live here (the builder shows them, the server enforces them):
- Only Admins and the Owner (`workflows.manage`) create, edit, activate or delete.
- Managers (`workflows.view_runs`) see workflows and runs; `workflows.retry` lets
  them retry or cancel runs.
- A workflow can only be activated when validation finds no errors. Activation
  freezes the draft into a new version; running runs keep the version they began with.
- Technical error details are shown to Admins and the Owner only.
"""

import copy
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Select, case, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.context import MemberContext
from app.core.errors import AppError
from app.models import (
    AssignmentGroup,
    Lead,
    OrganizationMembership,
    Workflow,
    WorkflowRun,
    WorkflowStepRun,
    WorkflowVersion,
)
from app.schemas.workflows import (
    DevFlags,
    GroupIn,
    GroupOut,
    IssueOut,
    LeadRef,
    RunDetail,
    RunItem,
    RunPage,
    StepOut,
    VersionOut,
    WorkflowCreate,
    WorkflowDetail,
    WorkflowItem,
    WorkflowStats,
    WorkflowUpdate,
)
from app.services import audit_service, draft_service
from app.services.lead_service import _member_ref
from app.workflows import engine, registry, templates
from app.workflows.actions.flow import ApprovalConfig, can_decide
from app.workflows.validation import errors, trigger_node, validate

# Plain-language help for the run page (WorkflowRun board: "What went wrong").
ERROR_HELP: dict[str, str] = {
    "EMAIL_PROVIDER_TIMEOUT": "Relay couldn't reach the email server. No email was sent. "
    "Check that Mailpit is running (or turn off “Simulate email outage”), then press Retry.",
    "EMAIL_SEND_FAILED": "The email server refused the message. Nothing was sent.",
    "EMAIL_OUTCOME_UNKNOWN": "The worker stopped in the middle of sending. To avoid a double email "
    "Relay won't resend by itself: check Mailpit first.",
    "AI_TASK_FAILED": "The local AI (Ollama) returned an error or an unusable answer. "
    "Check that Ollama is running, then retry.",
    "AI_TIMEOUT": "The AI worker didn't finish in time. It may be stopped or busy.",
    "AI_DRAFT_FAILED": "The AI couldn't write the reply. You can write it in the Inbox instead.",
    "DRAFT_IN_PROGRESS": "Someone is already working on a reply to this lead.",
    "DRAFT_NOT_APPROVED": "Emails are only sent after a person approves them.",
    "NO_EMAIL": "The lead has no email address.",
    "DEMO_FAILURE": "This step fails on purpose so you can see retries and the Retry button.",
    "INTERNAL_ERROR": "Something unexpected happened inside Relay. An admin can see the details.",
    "STEP_LIMIT": "A run may have at most 50 steps.",
    "GROUP_EMPTY": "Everyone in the assignment group is inactive. Add members to the group.",
}

TABS = ("all", "active", "draft", "paused", "failed")


def _now() -> datetime:
    return datetime.now(UTC)


def _include_dev() -> bool:
    return get_settings().app_env != "production"


def _can_manage(member: MemberContext) -> bool:
    return member.scope("workflows.manage") == "all"


def _require_manage(member: MemberContext) -> None:
    if not _can_manage(member):
        raise AppError(
            "PERMISSION_DENIED", "Only Admins and the Owner can change automations.", 403
        )


def _get(
    db: Session, member: MemberContext, workflow_id: uuid.UUID, lock: bool = False
) -> Workflow:
    query = select(Workflow).where(
        Workflow.id == workflow_id, Workflow.organization_id == member.organization.id
    )
    if lock:
        query = query.with_for_update()
    workflow = db.scalar(query)
    if workflow is None:
        raise AppError("WORKFLOW_NOT_FOUND", "This workflow doesn't exist.", 404)
    return workflow


def _member(db: Session, membership_id: uuid.UUID | None) -> OrganizationMembership | None:
    return db.get(OrganizationMembership, membership_id) if membership_id else None


def _trigger_label(definition: dict[str, Any]) -> tuple[str | None, str | None]:
    node = trigger_node(definition)
    if node is None:
        return None, None
    node_type = registry.get(str(node.get("type")))
    return str(node.get("type")), node_type.label if node_type else None


def _comparable(definition: dict[str, Any]) -> dict[str, Any]:
    nodes = [{k: v for k, v in n.items() if k != "position"} for n in definition.get("nodes", [])]
    edges = sorted(
        (e.get("source"), e.get("handle") or "out", e.get("target"))
        for e in definition.get("edges", [])
    )
    return {"nodes": sorted(nodes, key=lambda n: str(n.get("id"))), "edges": edges}


# ---------------------------------------------------------------- reading


def _run_stats(
    db: Session, organization_id: uuid.UUID, ids: list[uuid.UUID]
) -> dict[uuid.UUID, dict[str, Any]]:
    if not ids:
        return {}
    since = _now() - timedelta(days=7)
    rows = db.execute(
        select(
            WorkflowRun.workflow_id,
            func.count().filter(WorkflowRun.started_at >= since),
            func.count().filter(WorkflowRun.started_at >= since, WorkflowRun.status == "failed"),
            func.count().filter(WorkflowRun.started_at >= since, WorkflowRun.status == "completed"),
            func.max(WorkflowRun.started_at),
        )
        .where(
            WorkflowRun.organization_id == organization_id,
            WorkflowRun.workflow_id.in_(ids),
            WorkflowRun.is_test.is_(False),
        )
        .group_by(WorkflowRun.workflow_id)
    ).all()
    out: dict[uuid.UUID, dict[str, Any]] = {}
    for workflow_id, runs, failed, completed, last in rows:
        finished = failed + completed
        out[workflow_id] = {
            "runs_7d": runs,
            "failed_7d": failed,
            "success_rate": round(completed / finished * 100, 1) if finished else None,
            "last_run_at": last,
        }
    last_status = db.execute(
        select(WorkflowRun.workflow_id, WorkflowRun.status)
        .where(WorkflowRun.workflow_id.in_(ids), WorkflowRun.is_test.is_(False))
        .distinct(WorkflowRun.workflow_id)
        .order_by(WorkflowRun.workflow_id, WorkflowRun.started_at.desc())
    ).all()
    for workflow_id, status in last_status:
        out.setdefault(workflow_id, {})["last_run_status"] = status
    return out


def _item(db: Session, workflow: Workflow, stats: dict[str, Any]) -> WorkflowItem:
    version = (
        db.get(WorkflowVersion, workflow.current_version_id)
        if workflow.current_version_id
        else None
    )
    source = (
        version.definition if version and workflow.status != "draft" else workflow.draft_definition
    )
    trigger_type, trigger_label = _trigger_label(source)
    return WorkflowItem(
        id=workflow.id,
        name=workflow.name,
        description=workflow.description,
        status=workflow.status,  # type: ignore[arg-type]
        trigger_type=trigger_type,
        trigger_label=trigger_label,
        version=version.version if version else None,
        runs_7d=stats.get("runs_7d", 0),
        failed_7d=stats.get("failed_7d", 0),
        success_rate=stats.get("success_rate"),
        last_run_at=stats.get("last_run_at"),
        last_run_status=stats.get("last_run_status"),
        created_by=_member_ref(_member(db, workflow.created_by_membership_id)),
        updated_at=workflow.updated_at,
    )


def list_workflows(db: Session, member: MemberContext, tab: str) -> list[WorkflowItem]:
    workflows = list(
        db.scalars(
            select(Workflow)
            .where(Workflow.organization_id == member.organization.id)
            .order_by(Workflow.updated_at.desc())
        )
    )
    stats = _run_stats(db, member.organization.id, [w.id for w in workflows])
    items = [_item(db, w, stats.get(w.id, {})) for w in workflows]
    if tab == "failed":
        return [i for i in items if i.failed_7d > 0]
    if tab in ("active", "draft", "paused"):
        return [i for i in items if i.status == tab]
    return items


def stats(db: Session, member: MemberContext) -> WorkflowStats:
    org = member.organization.id
    counts = db.execute(
        select(
            func.count(),
            func.count().filter(Workflow.status == "active"),
        ).where(Workflow.organization_id == org)
    ).one()
    today = _now().replace(hour=0, minute=0, second=0, microsecond=0)
    since = _now() - timedelta(days=7)
    runs = db.execute(
        select(
            func.count().filter(WorkflowRun.started_at >= today),
            func.count().filter(WorkflowRun.started_at >= since, WorkflowRun.status == "completed"),
            func.count().filter(WorkflowRun.started_at >= since, WorkflowRun.status == "failed"),
            func.count().filter(WorkflowRun.status == "failed"),
            func.count().filter(WorkflowRun.status == "waiting_for_approval"),
        ).where(WorkflowRun.organization_id == org, WorkflowRun.is_test.is_(False))
    ).one()
    finished = runs[1] + runs[2]
    return WorkflowStats(
        total=counts[0],
        active=counts[1],
        runs_today=runs[0],
        success_rate_7d=round(runs[1] / finished * 100, 1) if finished else None,
        failed_open=runs[3],
        waiting_for_approval=runs[4],
    )


def detail(db: Session, member: MemberContext, workflow_id: uuid.UUID) -> WorkflowDetail:
    workflow = _get(db, member, workflow_id)
    stats_ = _run_stats(db, member.organization.id, [workflow.id]).get(workflow.id, {})
    item = _item(db, workflow, stats_)
    current = (
        db.get(WorkflowVersion, workflow.current_version_id)
        if workflow.current_version_id
        else None
    )
    versions = list(
        db.scalars(
            select(WorkflowVersion)
            .where(WorkflowVersion.workflow_id == workflow.id)
            .order_by(WorkflowVersion.version.desc())
            .limit(10)
        )
    )
    issues = validate(workflow.draft_definition, include_dev=_include_dev())
    return WorkflowDetail(
        **item.model_dump(),
        draft_definition=workflow.draft_definition,
        revision=workflow.revision,
        issues=[IssueOut(**i.as_dict()) for i in issues],
        has_unpublished_changes=current is None
        or _comparable(current.definition) != _comparable(workflow.draft_definition),
        versions=[
            VersionOut(
                version=v.version,
                created_at=v.created_at,
                published_by=_member_ref(_member(db, v.published_by_membership_id)),
            )
            for v in versions
        ],
        can_manage=_can_manage(member),
    )


# ---------------------------------------------------------------- changing


def _audit(
    db: Session, member: MemberContext, action: str, workflow: Workflow, **details: Any
) -> None:
    audit_service.record(
        db,
        organization_id=member.organization.id,
        actor_user_id=member.user.id,
        action=f"workflow.{action}",
        entity_type="workflow",
        entity_id=workflow.id,
        details={"name": workflow.name, **details},
    )


def create(db: Session, member: MemberContext, body: WorkflowCreate) -> Workflow:
    _require_manage(member)
    definition: dict[str, Any] = {"nodes": [], "edges": []}
    name, description = body.name, body.description
    if body.template_key:
        template = templates.get_template(body.template_key)
        if template is None or (template.get("dev_only") and not _include_dev()):
            raise AppError("TEMPLATE_NOT_FOUND", "That template doesn't exist.", 404)
        definition = template["definition"]
        name = name or template["name"]
        description = description or template["description"]
    workflow = Workflow(
        organization_id=member.organization.id,
        name=(name or "Untitled workflow").strip()[:120],
        description=description,
        status="draft",
        draft_definition=definition,
        template_key=body.template_key,
        created_by_membership_id=member.membership.id,
        updated_by_membership_id=member.membership.id,
    )
    db.add(workflow)
    db.flush()
    _audit(db, member, "created", workflow, template=body.template_key)
    db.commit()
    return workflow


def update(
    db: Session, member: MemberContext, workflow_id: uuid.UUID, body: WorkflowUpdate
) -> Workflow:
    _require_manage(member)
    workflow = _get(db, member, workflow_id, lock=True)
    if body.revision != workflow.revision:
        raise AppError(
            "WORKFLOW_CHANGED",
            "Someone else saved this workflow. Reload to see their changes.",
            409,
            {"revision": str(workflow.revision)},
        )
    if body.name is not None:
        workflow.name = body.name
    if "description" in body.model_fields_set:
        workflow.description = (body.description or "").strip() or None
    if body.definition is not None:
        workflow.draft_definition = body.definition.model_dump(mode="json")
    workflow.revision += 1
    workflow.updated_by_membership_id = member.membership.id
    db.commit()
    return workflow


def activate(db: Session, member: MemberContext, workflow_id: uuid.UUID) -> Workflow:
    _require_manage(member)
    workflow = _get(db, member, workflow_id, lock=True)
    problems = errors(validate(workflow.draft_definition, include_dev=_include_dev()))
    if problems:
        raise AppError(
            "WORKFLOW_INVALID",
            f"Fix {len(problems)} issue{'s' if len(problems) > 1 else ''} before activating: "
            f"{problems[0].message}",
            422,
        )
    current = (
        db.get(WorkflowVersion, workflow.current_version_id)
        if workflow.current_version_id
        else None
    )
    if current is None or _comparable(current.definition) != _comparable(workflow.draft_definition):
        number = (
            db.scalar(
                select(func.max(WorkflowVersion.version)).where(
                    WorkflowVersion.workflow_id == workflow.id
                )
            )
            or 0
        ) + 1
        current = WorkflowVersion(
            organization_id=workflow.organization_id,
            workflow_id=workflow.id,
            version=number,
            definition=copy.deepcopy(workflow.draft_definition),
            published_by_membership_id=member.membership.id,
        )
        db.add(current)
        db.flush()
        workflow.current_version_id = current.id
    trigger_type, _ = _trigger_label(current.definition)
    workflow.trigger_type = trigger_type
    workflow.status = "active"
    workflow.activated_at = _now()
    workflow.revision += 1
    _audit(db, member, "activated", workflow, version=current.version)
    db.commit()
    return workflow


def deactivate(db: Session, member: MemberContext, workflow_id: uuid.UUID) -> Workflow:
    _require_manage(member)
    workflow = _get(db, member, workflow_id, lock=True)
    if workflow.status == "active":
        workflow.status = "paused"
        workflow.revision += 1
        _audit(db, member, "deactivated", workflow)
        db.commit()
    return workflow


def duplicate(db: Session, member: MemberContext, workflow_id: uuid.UUID) -> Workflow:
    _require_manage(member)
    source = _get(db, member, workflow_id)
    copy_ = Workflow(
        organization_id=source.organization_id,
        name=f"Copy of {source.name}"[:120],
        description=source.description,
        status="draft",
        draft_definition=copy.deepcopy(source.draft_definition),
        template_key=source.template_key,
        created_by_membership_id=member.membership.id,
        updated_by_membership_id=member.membership.id,
    )
    db.add(copy_)
    db.flush()
    _audit(db, member, "duplicated", copy_, source_id=str(source.id))
    db.commit()
    return copy_


def delete(db: Session, member: MemberContext, workflow_id: uuid.UUID) -> None:
    _require_manage(member)
    workflow = _get(db, member, workflow_id, lock=True)
    if workflow.status == "active":
        raise AppError("WORKFLOW_ACTIVE", "Deactivate the workflow before deleting it.", 409)
    _audit(db, member, "deleted", workflow)
    db.delete(workflow)
    db.commit()


def test_run(
    db: Session, member: MemberContext, workflow_id: uuid.UUID, lead_id: uuid.UUID
) -> RunDetail:
    _require_manage(member)
    workflow = _get(db, member, workflow_id)
    problems = errors(validate(workflow.draft_definition, include_dev=_include_dev()))
    if problems:
        raise AppError("WORKFLOW_INVALID", f"Fix this first: {problems[0].message}", 422)
    lead = db.scalar(
        select(Lead).where(Lead.id == lead_id, Lead.organization_id == member.organization.id)
    )
    if lead is None:
        raise AppError("LEAD_NOT_FOUND", "Pick a lead from your organization.", 404)
    run = engine.run_test(db, workflow, lead, member.membership.id)
    db.commit()
    return run_detail(db, member, run.id)


# ---------------------------------------------------------------- runs


def _run_query(member: MemberContext) -> Select[tuple[WorkflowRun]]:
    return select(WorkflowRun).where(WorkflowRun.organization_id == member.organization.id)


def _step_counts(db: Session, ids: list[uuid.UUID]) -> dict[uuid.UUID, tuple[int, int]]:
    if not ids:
        return {}
    rows = db.execute(
        select(
            WorkflowStepRun.run_id,
            func.count(),
            func.sum(case((WorkflowStepRun.status.in_(("completed", "skipped")), 1), else_=0)),
        )
        .where(WorkflowStepRun.run_id.in_(ids))
        .group_by(WorkflowStepRun.run_id)
    ).all()
    return {run_id: (int(done or 0), int(total)) for run_id, total, done in rows}


def _run_item(run: WorkflowRun, counts: tuple[int, int]) -> RunItem:
    return RunItem(
        id=run.id,
        workflow_id=run.workflow_id,
        workflow_name=run.workflow.name,
        lead=LeadRef(id=run.lead.id, full_name=run.lead.full_name) if run.lead else None,
        status=run.status,  # type: ignore[arg-type]
        is_test=run.is_test,
        version_number=run.version_number,
        trigger_type=run.trigger_type,
        started_at=run.started_at,
        finished_at=run.finished_at,
        error_summary=run.error_summary,
        steps_done=counts[0],
        steps_total=counts[1],
    )


def list_runs(
    db: Session,
    member: MemberContext,
    *,
    workflow_id: uuid.UUID | None,
    status: str | None,
    lead_id: uuid.UUID | None,
    include_tests: bool,
    page: int,
    page_size: int = 25,
) -> RunPage:
    query = _run_query(member)
    if workflow_id:
        query = query.where(WorkflowRun.workflow_id == workflow_id)
    if status:
        query = query.where(WorkflowRun.status == status)
    if lead_id:
        query = query.where(WorkflowRun.lead_id == lead_id)
    if not include_tests:
        query = query.where(WorkflowRun.is_test.is_(False))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    runs = list(
        db.scalars(
            query.order_by(WorkflowRun.started_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).unique()
    )
    counts = _step_counts(db, [r.id for r in runs])
    return RunPage(items=[_run_item(r, counts.get(r.id, (0, 0))) for r in runs], total=total)


def _get_run(
    db: Session, member: MemberContext, run_id: uuid.UUID, lock: bool = False
) -> WorkflowRun:
    query = _run_query(member).where(WorkflowRun.id == run_id)
    if lock:
        query = query.with_for_update(of=WorkflowRun)
    run = db.scalar(query)
    if run is None:
        raise AppError("RUN_NOT_FOUND", "This run doesn't exist.", 404)
    return run


def _approval_config(run: WorkflowRun, step: WorkflowStepRun) -> ApprovalConfig:
    node = next((n for n in run.definition.get("nodes", []) if n.get("id") == step.node_id), None)
    try:
        return ApprovalConfig.model_validate((node or {}).get("config") or {})
    except ValueError:
        return ApprovalConfig()


def run_detail(db: Session, member: MemberContext, run_id: uuid.UUID) -> RunDetail:
    run = _get_run(db, member, run_id)
    steps = list(
        db.scalars(
            select(WorkflowStepRun)
            .where(WorkflowStepRun.run_id == run.id)
            .order_by(WorkflowStepRun.created_at, WorkflowStepRun.id)
        )
    )
    show_technical = member.scope("org.settings") == "all"
    done = sum(1 for s in steps if s.status in ("completed", "skipped"))
    previous = list(
        db.scalars(
            _run_query(member)
            .where(
                WorkflowRun.workflow_id == run.workflow_id,
                WorkflowRun.id != run.id,
                WorkflowRun.is_test.is_(run.is_test),
            )
            .order_by(WorkflowRun.started_at.desc())
            .limit(6)
        ).unique()
    )
    prev_counts = _step_counts(db, [r.id for r in previous])
    may_retry = member.scope("workflows.retry") == "all"
    step_out = []
    for s in steps:
        waiting_approval = s.node_type == "flow.approval" and s.status == "waiting"
        step_out.append(
            StepOut(
                id=s.id,
                node_id=s.node_id,
                node_type=s.node_type,
                label=s.label,
                status=s.status,
                attempt=s.attempt,
                max_attempts=s.max_attempts,
                input=s.input,
                output=s.output,
                output_handle=s.output_handle,
                error_code=s.error_code,
                error_message=s.error_message,
                error_help=ERROR_HELP.get(s.error_code or ""),
                technical_details=s.technical_details if show_technical else None,
                attempt_log=s.attempt_log,
                idempotency_key=s.idempotency_key,
                run_at=s.run_at,
                started_at=s.started_at,
                finished_at=s.finished_at,
                waiting_for_approval=waiting_approval,
                can_decide=waiting_approval
                and can_decide(member.role_key, _approval_config(run, s), member.permissions),
            )
        )
    return RunDetail(
        **_run_item(run, (done, len(steps))).model_dump(),
        definition=run.definition,
        trigger_payload={k: v for k, v in run.trigger_payload.items() if k != "_origin"},
        steps=step_out,
        previous_runs=[_run_item(r, prev_counts.get(r.id, (0, 0))) for r in previous],
        can_retry=may_retry and run.status == "failed" and not run.is_test,
        can_cancel=may_retry
        and run.status in ("running", "waiting_for_approval", "failed")
        and not run.is_test,
        show_technical=show_technical,
    )


def _require_retry(member: MemberContext) -> None:
    if member.scope("workflows.retry") != "all":
        raise AppError("PERMISSION_DENIED", "You can't retry or cancel runs.", 403)


def retry_run(db: Session, member: MemberContext, run_id: uuid.UUID) -> RunDetail:
    _require_retry(member)
    run = _get_run(db, member, run_id, lock=True)
    if run.status != "failed" or run.is_test:
        raise AppError("RUN_NOT_FAILED", "Only failed runs can be retried.", 409)
    steps = engine.retry(db, run)
    audit_service.record(
        db,
        organization_id=member.organization.id,
        actor_user_id=member.user.id,
        action="workflow.run_retried",
        entity_type="workflow_run",
        entity_id=run.id,
        details={"steps": [str(s) for s in steps]},
    )
    db.commit()
    if get_settings().ai_task_mode != "celery":
        engine.run_due_inline(db)  # no worker (tests / AI_TASK_MODE=off): run here
    return run_detail(db, member, run_id)


def cancel_run(db: Session, member: MemberContext, run_id: uuid.UUID) -> RunDetail:
    _require_retry(member)
    run = _get_run(db, member, run_id, lock=True)
    if run.status not in ("running", "waiting_for_approval", "failed") or run.is_test:
        raise AppError("RUN_FINISHED", "This run has already finished.", 409)
    engine.cancel(db, run)
    audit_service.record(
        db,
        organization_id=member.organization.id,
        actor_user_id=member.user.id,
        action="workflow.run_cancelled",
        entity_type="workflow_run",
        entity_id=run.id,
    )
    db.commit()
    return run_detail(db, member, run_id)


def decide(
    db: Session,
    member: MemberContext,
    run_id: uuid.UUID,
    step_id: uuid.UUID,
    decision: str,
    comment: str | None,
) -> RunDetail:
    run = _get_run(db, member, run_id)
    step = db.scalar(
        select(WorkflowStepRun).where(
            WorkflowStepRun.id == step_id, WorkflowStepRun.run_id == run.id
        )
    )
    if step is None or step.node_type != "flow.approval" or step.status != "waiting":
        raise AppError("NOT_WAITING", "This step isn't waiting for a decision any more.", 409)
    config = _approval_config(run, step)
    if not can_decide(member.role_key, config, member.permissions):
        raise AppError(
            "PERMISSION_DENIED",
            "Only Admins and the Owner can decide this one."
            if config.approver_role == "admin"
            else "Only Sales Managers and above can decide this.",
            403,
        )
    comment = (comment or "").strip() or None
    draft_id = (step.state or {}).get("draft_id")
    if draft_id:
        if decision == "approved":
            draft_service.approve(
                db, member, uuid.UUID(draft_id), comment
            )  # commits; queues the send
        else:
            if not comment:
                raise AppError(
                    "COMMENT_REQUIRED", "Say why you reject it.", 422, {"comment": "Required"}
                )
            draft_service.reject(db, member, uuid.UUID(draft_id), comment)
        step = db.get(WorkflowStepRun, step_id)
        assert step is not None  # noqa: S101 - still there
    else:
        step.state = {
            **(step.state or {}),
            "decision": decision,
            "decided_by": str(member.membership.id),
            "comment": comment,
        }
    engine.wake(db, step)
    db.commit()
    if get_settings().ai_task_mode != "celery":
        engine.run_due_inline(db)
    return run_detail(db, member, run_id)


# ---------------------------------------------------------------- catalogue, groups, dev flags


def node_types() -> list[dict[str, Any]]:
    return registry.catalogue(include_dev=_include_dev())


def template_list() -> list[dict[str, Any]]:
    return templates.listing(include_dev=_include_dev())


def _group_out(db: Session, group: AssignmentGroup) -> GroupOut:
    members = []
    for member_id in group.member_ids:
        membership = _member(db, uuid.UUID(member_id))
        ref = _member_ref(membership)
        if ref is not None and membership is not None and membership.status == "active":
            members.append(ref)
    return GroupOut(id=group.id, name=group.name, members=members)


def list_groups(db: Session, member: MemberContext) -> list[GroupOut]:
    groups = db.scalars(
        select(AssignmentGroup)
        .where(AssignmentGroup.organization_id == member.organization.id)
        .order_by(AssignmentGroup.name)
    )
    return [_group_out(db, g) for g in groups]


def _check_members(db: Session, member: MemberContext, ids: list[uuid.UUID]) -> list[str]:
    unique = list(dict.fromkeys(ids))
    found = set(
        db.scalars(
            select(OrganizationMembership.id).where(
                OrganizationMembership.id.in_(unique),
                OrganizationMembership.organization_id == member.organization.id,
                OrganizationMembership.status == "active",
            )
        )
    )
    if len(found) != len(unique):
        raise AppError("MEMBER_NOT_FOUND", "Pick active members of your organization.", 422)
    return [str(i) for i in unique]


def save_group(
    db: Session, member: MemberContext, body: GroupIn, group_id: uuid.UUID | None = None
) -> GroupOut:
    _require_manage(member)
    name = body.name.strip()
    if not name:
        raise AppError("VALIDATION_ERROR", "Give the group a name.", 422, {"name": "Required"})
    clash = db.scalar(
        select(AssignmentGroup.id).where(
            AssignmentGroup.organization_id == member.organization.id,
            func.lower(AssignmentGroup.name) == name.lower(),
            AssignmentGroup.id != group_id if group_id else True,
        )
    )
    if clash is not None:
        raise AppError(
            "NAME_TAKEN", "A group with this name already exists.", 409, {"name": "Taken"}
        )
    ids = _check_members(db, member, body.member_ids)
    if group_id:
        group = db.scalar(
            select(AssignmentGroup).where(
                AssignmentGroup.id == group_id,
                AssignmentGroup.organization_id == member.organization.id,
            )
        )
        if group is None:
            raise AppError("GROUP_NOT_FOUND", "This group doesn't exist.", 404)
        group.name, group.member_ids = name, ids
        group.next_index = 0
    else:
        group = AssignmentGroup(organization_id=member.organization.id, name=name, member_ids=ids)
        db.add(group)
    db.flush()
    db.commit()
    return _group_out(db, group)


def delete_group(db: Session, member: MemberContext, group_id: uuid.UUID) -> None:
    _require_manage(member)
    group = db.scalar(
        select(AssignmentGroup).where(
            AssignmentGroup.id == group_id,
            AssignmentGroup.organization_id == member.organization.id,
        )
    )
    if group is not None:
        db.delete(group)
        db.commit()


def dev_flags(member: MemberContext) -> DevFlags:
    return DevFlags(
        available=_include_dev(),
        simulate_email_outage=bool(
            (member.organization.dev_flags or {}).get("simulate_email_outage")
        ),
    )


def set_dev_flags(db: Session, member: MemberContext, simulate_email_outage: bool) -> DevFlags:
    if not _include_dev():
        raise AppError("NOT_AVAILABLE", "Developer switches are off in production.", 403)
    organization = member.organization
    organization.dev_flags = {
        **(organization.dev_flags or {}),
        "simulate_email_outage": simulate_email_outage,
    }
    audit_service.record(
        db,
        organization_id=organization.id,
        actor_user_id=member.user.id,
        action="integrations.dev_flags_updated",
        entity_type="organization",
        entity_id=organization.id,
        details={"simulate_email_outage": simulate_email_outage},
    )
    db.commit()
    return dev_flags(member)
