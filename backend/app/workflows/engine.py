"""The workflow engine: starts runs, executes steps, retries, approvals, cancel, tests.

How a run moves
---------------
1. An outbox event (or the schedule) matches an active workflow → `start_run`
   copies the workflow's published definition into a new run (version pinning)
   and records the trigger step.
2. Each next node becomes a `workflow_step_runs` row (UNIQUE run_id + node_id),
   and a Celery job `workflows.execute_step` is queued after the commit.
3. `execute_step` locks the row (FOR UPDATE SKIP LOCKED: two workers can never run
   the same step), runs the node inside a savepoint, and either
   - completes it → saves the output and creates the next steps,
   - waits      → status "waiting", checked again later (AI job, approval, delay),
   - fails      → retryable errors are tried again after 30 s / 2 min / 10 min,
                  others fail the run at once.
   Everything happens in ONE transaction, so a crash half-way changes nothing and
   the step simply runs again.
4. Celery Beat runs `workflows.tick` every 15 s to pick up steps that are due
   (retries, waits, and anything whose queue message was lost).

Safety nets: at most 50 steps per run; events caused by a workflow carry its id
(`_origin`) so a workflow never triggers itself, and chains stop after 3 levels.
"""

import logging
import traceback
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, run_after_commit
from app.core.tenancy import system_context
from app.models import (
    Conversation,
    EmailDraft,
    Event,
    Lead,
    Organization,
    PipelineStage,
    Workflow,
    WorkflowRun,
    WorkflowStepRun,
    WorkflowVersion,
)
from app.services import event_service
from app.workers import queue
from app.workflows import registry
from app.workflows.context import StepContext, StepError, StepResult
from app.workflows.triggers import EVENT_TRIGGERS, ScheduleConfig
from app.workflows.validation import trigger_node

logger = logging.getLogger(__name__)

BACKOFF = (timedelta(seconds=30), timedelta(minutes=2), timedelta(minutes=10))
MAX_STEPS = 50
MAX_DEPTH = 3
SCHEDULE_LEAD_LIMIT = 200
OPEN = ("pending", "running", "waiting")


def _now() -> datetime:
    return datetime.now(UTC)


def _node(definition: dict[str, Any], node_id: str) -> dict[str, Any] | None:
    for node in definition.get("nodes", []):
        if isinstance(node, dict) and node.get("id") == node_id:
            return node
    return None


def _label(node: dict[str, Any]) -> str:
    node_type = registry.get(str(node.get("type")))
    label = str(node.get("label") or (node_type.label if node_type else node.get("type")))
    return label[:120]


def _enqueue(db: Session, step_id: uuid.UUID) -> None:
    value = str(step_id)
    run_after_commit(db, lambda: queue.enqueue_workflow_step(value))


# ---------------------------------------------------------------- creating steps


def _new_step(
    db: Session, run: WorkflowRun, node: dict[str, Any], now: datetime
) -> uuid.UUID | None:
    """Create the step row once; a second attempt (two branches meeting) does nothing."""
    step_id = db.scalar(
        pg_insert(WorkflowStepRun)
        .values(
            id=uuid.uuid4(),
            organization_id=run.organization_id,
            run_id=run.id,
            node_id=node["id"],
            node_type=str(node.get("type")),
            label=_label(node),
            status="pending",
            run_at=now,
            idempotency_key=f"run:{run.id}:node:{node['id']}",
            input={"config": node.get("config") or {}},
            output={},
            state={},
            attempt_log=[],
        )
        .on_conflict_do_nothing(index_elements=["run_id", "node_id"])
        .returning(WorkflowStepRun.id)
    )
    return step_id


def _schedule_next(
    db: Session, run: WorkflowRun, node_id: str, handle: str, now: datetime
) -> list[uuid.UUID]:
    edges = [
        e
        for e in run.definition.get("edges", [])
        if e.get("source") == node_id and (e.get("handle") or "out") == handle
    ]
    if not edges and handle == "missing":  # nothing on "missing" → follow "no"
        edges = [
            e
            for e in run.definition.get("edges", [])
            if e.get("source") == node_id and e.get("handle") == "no"
        ]
    if not edges:
        return []
    count = db.scalar(select(func.count()).where(WorkflowStepRun.run_id == run.id)) or 0
    if count + len(edges) > MAX_STEPS:
        raise StepError("STEP_LIMIT", f"The run reached the limit of {MAX_STEPS} steps.")
    created: list[uuid.UUID] = []
    for edge in edges:
        node = _node(run.definition, str(edge.get("target")))
        if node is None:
            continue
        step_id = _new_step(db, run, node, now)
        if step_id is not None:
            created.append(step_id)
            if not run.is_test:
                _enqueue(db, step_id)
    return created


def refresh_run_status(db: Session, run: WorkflowRun, now: datetime) -> None:
    if run.status == "cancelled":
        return
    db.flush()
    steps = list(db.scalars(select(WorkflowStepRun).where(WorkflowStepRun.run_id == run.id)))
    open_steps = [s for s in steps if s.status in OPEN]
    if any(s.status == "failed" for s in steps):
        run.status = "failed"
        run.finished_at = None if open_steps else (run.finished_at or now)
    elif not open_steps:
        run.status = "completed"
        run.finished_at = now
        run.error_summary = None
    elif any(s.status == "waiting" and s.node_type == "flow.approval" for s in open_steps):
        run.status = "waiting_for_approval"
    else:
        run.status = "running"


# ---------------------------------------------------------------- starting runs


def start_run(
    db: Session,
    workflow: Workflow,
    definition: dict[str, Any],
    lead: Lead,
    *,
    trigger_key: str | None,
    payload: dict[str, Any],
    version: WorkflowVersion | None = None,
    event_id: uuid.UUID | None = None,
    is_test: bool = False,
    started_by: uuid.UUID | None = None,
    now: datetime | None = None,
) -> WorkflowRun | None:
    """Create the run and its trigger step. Returns None if this trigger already ran."""
    now = now or _now()
    trigger = trigger_node(definition)
    if trigger is None:
        return None
    run = WorkflowRun(
        organization_id=workflow.organization_id,
        workflow_id=workflow.id,
        version_id=version.id if version else None,
        version_number=version.version if version else None,
        definition=definition,
        lead_id=lead.id,
        trigger_type=str(trigger.get("type")),
        trigger_key=trigger_key,
        trigger_event_id=event_id,
        trigger_payload=payload,
        status="running",
        is_test=is_test,
        started_by_membership_id=started_by,
        started_at=now,
    )
    try:
        with db.begin_nested():
            db.add(run)
            db.flush()
    except IntegrityError:
        return None  # the unique index says: this event already started this workflow
    step = WorkflowStepRun(
        organization_id=run.organization_id,
        run_id=run.id,
        node_id=trigger["id"],
        node_type=run.trigger_type,
        label=_label(trigger),
        status="completed",
        attempt=1,
        run_at=now,
        input={"config": trigger.get("config") or {}},
        output={k: v for k, v in payload.items() if not k.startswith("_")}
        | {"lead": lead.full_name},
        output_handle="out",
        idempotency_key=f"run:{run.id}:node:{trigger['id']}",
        started_at=now,
        finished_at=now,
    )
    db.add(step)
    db.flush()
    _schedule_next(db, run, trigger["id"], "out", now)
    refresh_run_status(db, run, now)
    return run


def _lead_for_event(db: Session, event: Event) -> Lead | None:
    payload = event.payload or {}
    lead_id = payload.get("lead_id")
    if not lead_id and payload.get("conversation_id"):
        lead_id = db.scalar(
            select(Conversation.lead_id).where(
                Conversation.id == uuid.UUID(str(payload["conversation_id"]))
            )
        )
    if not lead_id:
        return None
    return db.scalar(
        select(Lead).where(
            Lead.id == uuid.UUID(str(lead_id)),
            Lead.organization_id == event.organization_id,
            Lead.archived_at.is_(None),
        )
    )


def on_event(db: Session, event: Event, now: datetime | None = None) -> int:
    """Start every active workflow whose trigger matches this event. Called by the dispatcher."""
    registry.load_all()
    trigger_key = EVENT_TRIGGERS.get(event.type)
    if trigger_key is None:
        return 0
    payload = event.payload or {}
    if payload.get("bulk_import") and not payload.get("run_automations"):
        return 0  # CSV import with automations off (the default): old contacts get no emails
    origin = payload.get("_origin") or {}
    if int(origin.get("depth", 0)) >= MAX_DEPTH:
        return 0
    workflows = list(
        db.scalars(
            select(Workflow).where(
                Workflow.organization_id == event.organization_id,
                Workflow.status == "active",
                Workflow.trigger_type == trigger_key,
                Workflow.current_version_id.is_not(None),
            )
        )
    )
    if not workflows:
        return 0
    lead = _lead_for_event(db, event)
    if lead is None:
        return 0
    started = 0
    for workflow in workflows:
        if str(workflow.id) == origin.get("workflow_id"):
            continue  # a workflow never triggers itself
        version = db.get(WorkflowVersion, workflow.current_version_id)
        if version is None:
            continue
        trigger = trigger_node(version.definition)
        node_type = registry.get(str(trigger.get("type"))) if trigger else None
        if trigger is None or node_type is None or node_type.handler is None:
            continue
        config, error = node_type.validate_config(trigger.get("config"))
        if error or config is None or not node_type.handler(config, payload, lead):
            continue
        run = start_run(
            db,
            workflow,
            version.definition,
            lead,
            trigger_key=f"event:{event.id}",
            payload=payload,
            version=version,
            event_id=event.id,
            now=now,
        )
        started += run is not None
    return started


# ---------------------------------------------------------------- executing a step


def execute_step(step_id: object, now: datetime | None = None) -> str:
    """Celery job: run one step (safe to call twice; the second call does nothing)."""
    with SessionLocal() as db, system_context(db):
        return run_step(db, uuid.UUID(str(step_id)), now or _now())


def run_step(db: Session, step_id: uuid.UUID, now: datetime) -> str:
    step = db.scalar(
        select(WorkflowStepRun)
        .where(WorkflowStepRun.id == step_id)
        .with_for_update(skip_locked=True)
    )
    if step is None:
        db.rollback()
        return "busy"
    if step.status not in ("pending", "waiting"):
        db.rollback()
        return step.status
    if step.run_at > now + timedelta(seconds=1):
        db.rollback()
        return "not_due"
    run = db.scalar(
        select(WorkflowRun)
        .where(WorkflowRun.id == step.run_id)
        .with_for_update(of=WorkflowRun)  # the lead join is nullable: lock only the run row
    )
    assert run is not None  # noqa: S101 - FK
    if run.status in ("cancelled", "completed"):
        step.status = "cancelled"
        db.commit()
        return "cancelled"

    node = _node(run.definition, step.node_id)
    node_type = registry.get(str(node.get("type"))) if node else None
    if node is None or node_type is None or node_type.handler is None:
        _fail(db, run, step, {}, StepError("UNKNOWN_STEP", "This step type no longer exists."), now)
        db.commit()
        return "failed"
    config, error = node_type.validate_config(node.get("config"))
    if error or config is None:
        _fail(db, run, step, {}, StepError("CONFIG_INVALID", f"Invalid settings: {error}"), now)
        db.commit()
        return "failed"

    if step.status == "pending":
        step.attempt += 1
        step.started_at = step.started_at or now
    organization = db.get(Organization, run.organization_id)
    assert organization is not None  # noqa: S101 - FK
    lead = db.get(Lead, run.lead_id) if run.lead_id else None
    ctx = StepContext(
        db=db,
        run=run,
        step=step,
        organization=organization,
        lead=lead,
        now=now,
        test=run.is_test,
        state=dict(step.state or {}),
    )
    depth = int((run.trigger_payload.get("_origin") or {}).get("depth", 0)) + 1
    db.info["workflow_origin"] = {
        "workflow_id": str(run.workflow_id),
        "run_id": str(run.id),
        "depth": depth,
    }
    try:
        with db.begin_nested():
            result: StepResult = node_type.handler(ctx, config)
            if not result.wait:
                _complete(db, run, step, ctx, result, now)
    except StepError as exc:
        _fail(db, run, step, ctx.state, exc, now)
        outcome = step.status
    except Exception:
        logger.exception("Workflow step %s crashed", step.id)
        _fail(
            db,
            run,
            step,
            ctx.state,
            StepError(
                "INTERNAL_ERROR",
                "Something went wrong inside Relay while running this step.",
                retryable=True,
                technical=traceback.format_exc()[-7000:],
            ),
            now,
        )
        outcome = step.status
    else:
        if result.wait:
            step.state = ctx.state
            step.status = "waiting"
            step.run_at = now + result.wait
            if result.output:
                step.output = {**(step.output or {}), **result.output}
            outcome = "waiting"
        else:
            outcome = "completed"
    finally:
        db.info.pop("workflow_origin", None)
    refresh_run_status(db, run, now)
    db.commit()
    return outcome


def _complete(
    db: Session,
    run: WorkflowRun,
    step: WorkflowStepRun,
    ctx: StepContext,
    result: StepResult,
    now: datetime,
) -> None:
    step.state = ctx.state
    step.status = "completed"
    step.output = {**(step.output or {}), **result.output}
    step.output_handle = result.handle
    step.finished_at = now
    step.error_code = None
    step.error_message = None
    _schedule_next(db, run, step.node_id, result.handle, now)


def _fail(
    db: Session,
    run: WorkflowRun,
    step: WorkflowStepRun,
    state: dict[str, Any],
    exc: StepError,
    now: datetime,
) -> None:
    step.state = state
    if exc.attempts:
        step.attempt, step.max_attempts = exc.attempts
    step.attempt_log = [
        *(step.attempt_log or []),
        {"attempt": step.attempt, "at": now.isoformat(), "code": exc.code, "message": exc.message},
    ][-20:]
    step.error_code = exc.code
    step.error_message = exc.message[:1000]
    step.technical_details = exc.technical[:8000] if exc.technical else None
    if exc.output:
        step.output = {**(step.output or {}), **exc.output}
    if exc.retryable and step.attempt < step.max_attempts:
        step.status = "pending"
        step.run_at = now + BACKOFF[min(step.attempt - 1, len(BACKOFF) - 1)]
        return
    step.status = "failed"
    step.finished_at = now
    run.error_summary = f"{step.label}: {exc.message}"[:500]
    if run.is_test:
        return
    workflow = db.get(Workflow, run.workflow_id)
    event_service.emit(
        db,
        run.organization_id,
        "workflow.run_failed",
        {"run_id": str(run.id), "workflow_id": str(run.workflow_id), "error_code": exc.code},
    )
    if workflow is not None and workflow.created_by_membership_id:
        event_service.notify(
            db,
            organization_id=run.organization_id,
            recipient_membership_id=workflow.created_by_membership_id,
            notification_type="workflow.run_failed",
            title=f"Automation failed: {workflow.name}",
            body=run.error_summary,
            link=f"/automations/runs/{run.id}",
        )


# ---------------------------------------------------------------- beat jobs


def due_step_ids(db: Session, now: datetime, limit: int = 200) -> list[uuid.UUID]:
    return list(
        db.scalars(
            select(WorkflowStepRun.id)
            .join(WorkflowRun, WorkflowRun.id == WorkflowStepRun.run_id)
            .where(
                WorkflowStepRun.status.in_(("pending", "waiting")),
                WorkflowStepRun.run_at <= now,
                WorkflowRun.is_test.is_(False),
                WorkflowRun.status.not_in(("cancelled", "completed")),
            )
            .order_by(WorkflowStepRun.run_at)
            .limit(limit)
        )
    )


def tick(db: Session, now: datetime | None = None) -> int:
    """Queue every step that is due. Duplicates are harmless (row lock + status check)."""
    ids = due_step_ids(db, now or _now())
    for step_id in ids:
        queue.enqueue_workflow_step(str(step_id))
    db.rollback()
    return len(ids)


def run_due_inline(db: Session, now: datetime | None = None, max_rounds: int = 100) -> int:
    """Execute due steps in this process (tests and `AI_TASK_MODE=off`)."""
    done = 0
    for _ in range(max_rounds):
        moment = now or _now()
        ids = due_step_ids(db, moment)
        db.rollback()
        if not ids:
            break
        for step_id in ids:
            run_step(db, step_id, moment)
            done += 1
    return done


def _schedule_slot(config: ScheduleConfig, tz: ZoneInfo, now: datetime) -> datetime:
    local = now.astimezone(tz)
    if config.frequency == "hourly":
        slot = local.replace(minute=0, second=0, microsecond=0)
    else:
        hour, minute = (int(x) for x in config.time.split(":"))
        slot = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if slot > local:
            slot -= timedelta(days=1)
    return slot.astimezone(UTC)


def run_schedules(db: Session, now: datetime | None = None) -> int:
    """Start scheduled workflows whose time has come (one run per matching lead)."""
    now = now or _now()
    started = 0
    workflows = list(
        db.scalars(
            select(Workflow).where(
                Workflow.status == "active", Workflow.trigger_type == "trigger.schedule"
            )
        )
    )
    for workflow in workflows:
        version = (
            db.get(WorkflowVersion, workflow.current_version_id)
            if workflow.current_version_id
            else None
        )
        trigger = trigger_node(version.definition) if version else None
        if version is None or trigger is None:
            continue
        try:
            config = ScheduleConfig.model_validate(trigger.get("config") or {})
        except ValueError:
            continue
        organization = db.get(Organization, workflow.organization_id)
        assert organization is not None  # noqa: S101 - FK
        slot = _schedule_slot(config, ZoneInfo(organization.timezone), now)
        if workflow.activated_at and slot < workflow.activated_at:
            continue
        if workflow.last_scheduled_for and slot <= workflow.last_scheduled_for:
            continue
        if now - slot > timedelta(hours=1):
            continue  # don't catch up on old slots after downtime
        workflow.last_scheduled_for = slot
        last_contact = func.coalesce(Lead.last_contacted_at, Lead.created_at)
        query = select(Lead).where(
            Lead.organization_id == workflow.organization_id,
            Lead.archived_at.is_(None),
            last_contact <= now - timedelta(days=config.min_days_since_contact),
        )
        if config.stage_kind == "open":
            query = query.join(PipelineStage, PipelineStage.id == Lead.stage_id).where(
                PipelineStage.kind == "open"
            )
        leads = list(db.scalars(query.order_by(last_contact).limit(SCHEDULE_LEAD_LIMIT)))
        for lead in leads:
            run = start_run(
                db,
                workflow,
                version.definition,
                lead,
                trigger_key=f"schedule:{slot.isoformat()}",
                payload={"scheduled_for": slot.isoformat()},
                version=version,
                now=now,
            )
            started += run is not None
    db.commit()
    return started


# ---------------------------------------------------------------- people acting on runs


def retry(db: Session, run: WorkflowRun, now: datetime | None = None) -> list[uuid.UUID]:
    """Retry from the failed step(s): finished steps are never run again."""
    now = now or _now()
    failed = list(
        db.scalars(
            select(WorkflowStepRun).where(
                WorkflowStepRun.run_id == run.id, WorkflowStepRun.status == "failed"
            )
        )
    )
    for step in failed:
        step.status = "pending"
        step.run_at = now
        step.max_attempts = step.attempt + 3
        step.finished_at = None
        step.error_code = None
        step.error_message = None
        step.technical_details = None
        step.state = {**(step.state or {}), "manual_retry": True}
        _enqueue(db, step.id)
    run.status = "running"
    run.finished_at = None
    run.error_summary = None
    refresh_run_status(db, run, now)
    return [s.id for s in failed]


def cancel(db: Session, run: WorkflowRun, now: datetime | None = None) -> None:
    now = now or _now()
    steps = list(
        db.scalars(
            select(WorkflowStepRun).where(
                WorkflowStepRun.run_id == run.id, WorkflowStepRun.status.in_(OPEN)
            )
        )
    )
    for step in steps:
        draft_id = (step.state or {}).get("draft_id")
        if step.node_type == "flow.approval" and draft_id:
            draft = db.get(EmailDraft, uuid.UUID(draft_id))
            if draft is not None and draft.status == "submitted":
                draft.status = "withdrawn"
        step.status = "cancelled"
        step.finished_at = now
    run.status = "cancelled"
    run.finished_at = now


def wake(db: Session, step: WorkflowStepRun, now: datetime | None = None) -> None:
    """Check a waiting step right away (after an approval decision)."""
    step.run_at = now or _now()
    _enqueue(db, step.id)


def run_test(
    db: Session,
    workflow: Workflow,
    lead: Lead,
    started_by: uuid.UUID,
    now: datetime | None = None,
) -> WorkflowRun:
    """Dry run of the current draft: real conditions; actions only say what they would do."""
    now = now or _now()
    run = start_run(
        db,
        workflow,
        workflow.draft_definition,
        lead,
        trigger_key=None,
        payload={"test": True},
        is_test=True,
        started_by=started_by,
        now=now,
    )
    assert run is not None  # noqa: S101 - test runs have no trigger key, never conflict
    db.commit()
    for _ in range(MAX_STEPS + 5):
        pending = db.scalar(
            select(WorkflowStepRun.id)
            .where(WorkflowStepRun.run_id == run.id, WorkflowStepRun.status.in_(("pending",)))
            .limit(1)
        )
        if pending is None:
            break
        run_step(db, pending, now)
    return run


def active_counts(db: Session, organization_id: uuid.UUID) -> dict[str, int]:
    rows = db.execute(
        select(WorkflowRun.status, func.count())
        .where(WorkflowRun.organization_id == organization_id, WorkflowRun.is_test.is_(False))
        .group_by(WorkflowRun.status)
    ).all()
    return {status: count for status, count in rows}
