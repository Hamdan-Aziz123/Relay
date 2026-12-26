"""The CRM pipeline: moving leads between stages, the board, and pipeline settings.

Stage transition rules (decisions D7 and D9, AIStates board)
------------------------------------------------------------
- open  → open        allowed
- open  → Won / Lost  allowed; Lost needs a reason
- Won / Lost → open   only by *reopening* (POST /leads/{id}/reopen)
- Won ↔ Lost          not directly: reopen first, then close again
- the target stage must belong to the lead's own pipeline

Why the server checks again
---------------------------
The board already refuses invalid drops, but a browser can be outdated, buggy
or tampered with. The server is the source of truth: it checks permission,
version, pipeline and rules on every move, and only then saves.

Moving a lead, step by step (`move`)
------------------------------------
1. Load the lead the member may see (404 otherwise) and lock its row.
2. Check the member may move it (`pipeline.move_stage`, "assigned" for agents).
3. Compare versions: if someone moved it since the board loaded → 409.
4. Check the target stage is in the same pipeline.
5. Check the transition rules (and the Lost reason).
6. Save the stage, card position and new version.
7. Record the timeline entry and the `lead.stage_changed` event, then commit.
"""

import time
import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core.context import MemberContext
from app.core.errors import AppError
from app.core.queries import escape_like
from app.models import Lead, Pipeline, PipelineStage
from app.models._types import utcnow
from app.schemas.leads import MemberRef, PipelineOut, StageOut
from app.schemas.pipeline import (
    LOST_REASONS,
    BoardCard,
    BoardColumn,
    BoardFilters,
    BoardResponse,
    BoardSort,
    ColumnPage,
    PipelineAdmin,
    PipelineSummary,
    ReopenRequest,
    StageMove,
    StageMoveResult,
)
from app.services import activity_service, audit_service, event_service
from app.services.pipeline_defaults import DEFAULT_STAGES

CARDS_PER_COLUMN = 20
MAX_PAGE = 50

SORTS = {
    "last_activity": (Lead.last_activity_at.desc(),),
    "created": (Lead.created_at.desc(),),
    "value": (Lead.deal_value.desc().nulls_last(),),
    "score": (Lead.score.desc().nulls_last(),),
    "manual": (Lead.position.asc(),),
}


def top_position() -> float:
    """Position for a card that should appear at the top of a column (newest first)."""
    return -time.time()


# ---------------------------------------------------------------- helpers


def stage_out(stage: PipelineStage) -> StageOut:
    return StageOut(
        id=stage.id,
        name=stage.name,
        kind=stage.kind,  # type: ignore[arg-type]
        color=stage.color,
        position=stage.position,
    )


def pipeline_out(pipeline: Pipeline) -> PipelineOut:
    return PipelineOut(
        id=pipeline.id, name=pipeline.name, stages=[stage_out(s) for s in pipeline.stages]
    )


def to_card(lead: Lead) -> BoardCard:
    return BoardCard(
        id=lead.id,
        stage_id=lead.stage_id,
        version=lead.version,
        full_name=lead.full_name,
        score=lead.score,
        qualification_status=lead.qualification_status,
        priority=lead.priority,  # type: ignore[arg-type]
        interest=lead.interest,
        location=lead.location,
        source=lead.source,  # type: ignore[arg-type]
        deal_value=float(lead.deal_value) if lead.deal_value is not None else None,
        currency=lead.budget_currency,
        owner=(
            MemberRef(membership_id=lead.owner.id, full_name=lead.owner.user.full_name)
            if lead.owner
            else None
        ),
        last_activity_at=lead.last_activity_at,
        next_follow_up_at=lead.next_follow_up_at,
        next_follow_up_note=lead.next_follow_up_note,
    )


def _org_pipeline(db: Session, member: MemberContext, pipeline_id: uuid.UUID | None) -> Pipeline:
    query = select(Pipeline).where(Pipeline.organization_id == member.organization.id)
    query = (
        query.where(Pipeline.id == pipeline_id) if pipeline_id else query.where(Pipeline.is_default)
    )
    pipeline = db.scalar(query)
    if pipeline is None:
        raise AppError("PIPELINE_NOT_FOUND", "Pipeline not found.", 404)
    return pipeline


def _org_stage(db: Session, member: MemberContext, stage_id: uuid.UUID) -> PipelineStage:
    stage = db.scalar(
        select(PipelineStage).where(
            PipelineStage.id == stage_id,
            PipelineStage.organization_id == member.organization.id,
        )
    )
    if stage is None:
        raise AppError("STAGE_NOT_FOUND", "Stage not found.", 404)
    return stage


# ---------------------------------------------------------------- moving


def apply_stage_change(
    db: Session,
    member: MemberContext | None,
    lead: Lead,
    target: PipelineStage,
    *,
    lost_reason: str | None,
    lost_details: str | None = None,
    reopen: bool = False,
    position: float | None = None,
) -> PipelineStage:
    """Check the rules and move the lead (steps 4-7). Returns the previous stage.

    Used by the board, the lead page (PATCH /leads/{id}) and bulk actions, so
    every way of moving a lead follows the same rules. The caller commits.
    `member` is None when an automation moves the lead (Phase 8).
    """
    if target.pipeline_id != lead.pipeline_id:
        raise AppError(
            "STAGE_NOT_FOUND",
            "That stage isn't part of this lead's pipeline.",
            422,
            {"stage_id": "Unknown stage"},
        )
    current = lead.stage
    if current.is_terminal:
        if not reopen:
            raise AppError(
                "REOPEN_REQUIRED",
                f"Can't move {current.name} → {target.name}. Reopen the deal first.",
                409,
            )
        if target.is_terminal:
            raise AppError(
                "INVALID_TRANSITION",
                "A reopened lead goes back to an open stage first.",
                409,
            )
    if target.kind == "lost":
        if not lost_reason:
            raise AppError(
                "LOST_REASON_REQUIRED",
                "Say why the lead was lost.",
                422,
                {"lost_reason": "Required"},
            )
        lead.lost_reason = lost_reason
        lead.lost_details = lost_details or None
    else:
        lead.lost_reason = None
        lead.lost_details = None
    if target.kind == "won" and lead.deal_value is None:
        lead.deal_value = lead.budget_amount

    lead.stage_id = target.id
    lead.stage = target
    lead.closed_at = utcnow() if target.is_terminal else None  # dashboard: won / lost when
    lead.version += 1
    lead.position = position if position is not None else top_position()

    if current.is_terminal:
        summary = f"Lead reopened: {current.name} → {target.name}"
    else:
        summary = f"Stage changed: {current.name} → {target.name}"
    if target.kind == "lost" and lost_reason:
        summary += f" · {lost_reason}"
    activity_service.record(
        db,
        lead,
        activity_type="stage_changed",
        summary=summary if member else f"{summary} (automation)",
        actor_type="user" if member else "system",
        actor_membership_id=member.membership.id if member else None,
        details={
            "from": current.name,
            "to": target.name,
            "lost_reason": lost_reason,
            "lost_details": lost_details,
        },
    )
    event_service.emit(
        db,
        lead.organization_id,
        "lead.stage_changed",
        {
            "lead_id": str(lead.id),
            "from": current.name,
            "to": target.name,
            "to_kind": target.kind,
            "to_stage_id": str(target.id),
        },
    )
    return current


def _locked_lead(db: Session, member: MemberContext, lead_id: uuid.UUID) -> Lead:
    from app.services.lead_service import visible

    lead = db.scalar(
        visible(select(Lead), member).where(Lead.id == lead_id).with_for_update(of=Lead)
    )
    if lead is None:
        raise AppError("LEAD_NOT_FOUND", "Lead not found.", 404)
    return lead


def _check_can_move(member: MemberContext, lead: Lead) -> None:
    scope = member.scope("pipeline.move_stage")
    if scope == "all" or (scope == "assigned" and lead.owner_membership_id == member.membership.id):
        return
    raise AppError("PERMISSION_DENIED", "You can only move leads assigned to you.", 403)


def _check_version(lead: Lead, version: int) -> None:
    if lead.version != version:
        raise AppError(
            "VERSION_CONFLICT",
            "Someone else just changed this lead. The board has been refreshed: try again.",
            409,
        )


def _drop_position(
    db: Session,
    lead: Lead,
    stage_id: uuid.UUID,
    after_id: uuid.UUID | None,
    before_id: uuid.UUID | None,
) -> float:
    """Fractional index between the neighbours of the drop point."""

    def position_of(card_id: uuid.UUID | None) -> float | None:
        if card_id is None or card_id == lead.id:
            return None
        value = db.scalar(
            select(Lead.position).where(
                Lead.id == card_id,
                Lead.stage_id == stage_id,
                Lead.organization_id == lead.organization_id,
            )
        )
        return float(value) if value is not None else None

    above, below = position_of(after_id), position_of(before_id)
    if above is not None and below is not None:
        return (above + below) / 2
    if above is not None:
        return above + 1
    if below is not None:
        return below - 1
    top = db.scalar(
        select(func.min(Lead.position)).where(
            Lead.stage_id == stage_id,
            Lead.organization_id == lead.organization_id,
            Lead.id != lead.id,
        )
    )
    return float(top) - 1 if top is not None else top_position()


def move(
    db: Session, member: MemberContext, lead_id: uuid.UUID, body: StageMove
) -> StageMoveResult:
    lead = _locked_lead(db, member, lead_id)
    _check_can_move(member, lead)
    _check_version(lead, body.version)
    target = _org_stage(db, member, body.stage_id)
    previous_reason, previous_details = lead.lost_reason, lead.lost_details
    from_stage = lead.stage
    position = _drop_position(db, lead, target.id, body.after_id, body.before_id)

    if target.id == lead.stage_id:
        # Same column: only the manual order changes (no timeline entry).
        lead.position = position
        lead.version += 1
    else:
        apply_stage_change(
            db,
            member,
            lead,
            target,
            lost_reason=body.lost_reason,
            lost_details=body.lost_details,
            position=position,
        )
    db.commit()
    db.refresh(lead)
    return StageMoveResult(
        card=to_card(lead),
        from_stage=stage_out(from_stage),
        to_stage=stage_out(lead.stage),
        previous_lost_reason=previous_reason,
        previous_lost_details=previous_details,
    )


def reopen(
    db: Session, member: MemberContext, lead_id: uuid.UUID, body: ReopenRequest
) -> StageMoveResult:
    lead = _locked_lead(db, member, lead_id)
    _check_can_move(member, lead)
    _check_version(lead, body.version)
    if not lead.stage.is_terminal:
        raise AppError("NOT_CLOSED", "Only Won or Lost leads can be reopened.", 409)
    pipeline = db.get(Pipeline, lead.pipeline_id)
    assert pipeline is not None  # noqa: S101 - FK guarantees it
    if body.stage_id is None:
        target = next(s for s in pipeline.stages if not s.is_terminal)
    else:
        target = _org_stage(db, member, body.stage_id)
    previous_reason, previous_details = lead.lost_reason, lead.lost_details
    from_stage = lead.stage
    apply_stage_change(db, member, lead, target, lost_reason=None, reopen=True)
    db.commit()
    db.refresh(lead)
    return StageMoveResult(
        card=to_card(lead),
        from_stage=stage_out(from_stage),
        to_stage=stage_out(lead.stage),
        previous_lost_reason=previous_reason,
        previous_lost_details=previous_details,
    )


# ---------------------------------------------------------------- the board


def _filtered(
    query: Select[Any], member: MemberContext, pipeline_id: uuid.UUID, filters: BoardFilters
) -> Select[Any]:
    from app.services.lead_service import visible

    query = visible(query, member).where(
        Lead.pipeline_id == pipeline_id, Lead.archived_at.is_(None)
    )
    if filters.q:
        pattern = f"%{escape_like(filters.q.lower())}%"
        text = func.lower(
            Lead.full_name
            + " "
            + func.coalesce(Lead.email_normalized, "")
            + " "
            + func.coalesce(Lead.company_name, "")
            + " "
            + func.coalesce(Lead.interest, "")
        )
        query = query.where(text.like(pattern, escape="\\"))
    if filters.owner:
        ids = [uuid.UUID(v) for v in filters.owner if v != "unassigned"]
        conditions = []
        if ids:
            conditions.append(Lead.owner_membership_id.in_(ids))
        if "unassigned" in filters.owner:
            conditions.append(Lead.owner_membership_id.is_(None))
        query = query.where(or_(*conditions))
    if filters.priority:
        query = query.where(Lead.priority.in_(filters.priority))
    if filters.created_from:
        query = query.where(func.date(Lead.created_at) >= filters.created_from)
    return query


def _cards(
    db: Session,
    member: MemberContext,
    pipeline_id: uuid.UUID,
    stage_id: uuid.UUID,
    filters: BoardFilters,
    sort: BoardSort,
    offset: int,
    limit: int,
) -> list[Lead]:
    query = (
        _filtered(select(Lead), member, pipeline_id, filters)
        .where(Lead.stage_id == stage_id)
        .order_by(*SORTS[sort], Lead.id)
        .offset(offset)
        .limit(limit)
    )
    return list(db.scalars(query).unique())


def board(
    db: Session,
    member: MemberContext,
    pipeline_id: uuid.UUID | None,
    filters: BoardFilters,
    sort: BoardSort,
) -> BoardResponse:
    pipeline = _org_pipeline(db, member, pipeline_id)
    stats = {
        stage_id: (int(count), Decimal(total))
        for stage_id, count, total in db.execute(
            _filtered(
                select(
                    Lead.stage_id, func.count(Lead.id), func.coalesce(func.sum(Lead.deal_value), 0)
                ),
                member,
                pipeline.id,
                filters,
            ).group_by(Lead.stage_id)
        ).all()
    }
    columns: list[BoardColumn] = []
    for stage in pipeline.stages:
        count, total = stats.get(stage.id, (0, Decimal(0)))
        cards = (
            _cards(db, member, pipeline.id, stage.id, filters, sort, 0, CARDS_PER_COLUMN)
            if count
            else []
        )
        columns.append(
            BoardColumn(
                stage=stage_out(stage),
                count=count,
                total_value=float(total),
                cards=[to_card(lead) for lead in cards],
                next_offset=len(cards) if count > len(cards) else None,
            )
        )
    pipelines = db.scalars(
        select(Pipeline)
        .where(Pipeline.organization_id == member.organization.id)
        .order_by(Pipeline.position, Pipeline.created_at)
    )
    return BoardResponse(
        pipeline=pipeline_out(pipeline),
        pipelines=[
            PipelineSummary(id=p.id, name=p.name, is_default=p.is_default) for p in pipelines
        ],
        columns=columns,
        total_count=sum(c.count for c in columns),
        # "in pipeline" = deals still open (Won and Lost are reported separately).
        total_value=sum(c.total_value for c in columns if c.stage.kind == "open"),
        currency=member.organization.currency,
        lost_reasons=list(LOST_REASONS),
    )


def column_page(
    db: Session,
    member: MemberContext,
    stage_id: uuid.UUID,
    filters: BoardFilters,
    sort: BoardSort,
    offset: int,
    limit: int,
) -> ColumnPage:
    stage = _org_stage(db, member, stage_id)
    limit = min(limit, MAX_PAGE)
    cards = _cards(db, member, stage.pipeline_id, stage.id, filters, sort, offset, limit + 1)
    more = len(cards) > limit
    return ColumnPage(
        cards=[to_card(lead) for lead in cards[:limit]],
        next_offset=offset + limit if more else None,
    )


# ---------------------------------------------------------------- pipeline settings (Admins)


def _audit(
    db: Session, member: MemberContext, action: str, entity_id: uuid.UUID, details: dict[str, Any]
) -> None:
    audit_service.record(
        db,
        organization_id=member.organization.id,
        actor_user_id=member.user.id,
        action=action,
        entity_type="pipeline",
        entity_id=entity_id,
        details=details,
    )


def _renumber(db: Session, pipeline: Pipeline, open_stages: list[PipelineStage]) -> None:
    """Open stages first in the given order, then Won, then Lost.

    The unique (pipeline, position) rule is checked at commit time
    (DEFERRABLE), so positions can be shuffled freely here.
    """
    terminal = sorted(
        (s for s in pipeline.stages if s.is_terminal), key=lambda s: (s.kind != "won", s.position)
    )
    for index, stage in enumerate([*open_stages, *terminal], start=1):
        stage.position = index
    db.flush()


def admin_list(db: Session, member: MemberContext) -> list[PipelineAdmin]:
    counts = {
        str(stage_id): int(count)
        for stage_id, count in db.execute(
            select(Lead.stage_id, func.count(Lead.id))
            .where(Lead.organization_id == member.organization.id)
            .group_by(Lead.stage_id)
        ).all()
    }
    pipelines = db.scalars(
        select(Pipeline)
        .where(Pipeline.organization_id == member.organization.id)
        .order_by(Pipeline.position, Pipeline.created_at)
    )
    return [
        PipelineAdmin(
            **pipeline_out(p).model_dump(),
            is_default=p.is_default,
            lead_counts={str(s.id): counts.get(str(s.id), 0) for s in p.stages},
        )
        for p in pipelines
    ]


def create_pipeline(db: Session, member: MemberContext, name: str) -> Pipeline:
    position = db.scalar(
        select(func.coalesce(func.max(Pipeline.position), 0)).where(
            Pipeline.organization_id == member.organization.id
        )
    )
    pipeline = Pipeline(
        organization_id=member.organization.id,
        name=name,
        is_default=False,
        position=int(position or 0) + 1,
    )
    db.add(pipeline)
    db.flush()
    for index, (stage_name, kind, color) in enumerate(DEFAULT_STAGES, start=1):
        db.add(
            PipelineStage(
                organization_id=member.organization.id,
                pipeline_id=pipeline.id,
                name=stage_name,
                kind=kind,
                color=color,
                position=index,
            )
        )
    _audit(db, member, "pipeline.created", pipeline.id, {"name": name})
    db.commit()
    db.refresh(pipeline)
    return pipeline


def update_pipeline(
    db: Session, member: MemberContext, pipeline_id: uuid.UUID, name: str | None, make_default: bool
) -> None:
    pipeline = _org_pipeline(db, member, pipeline_id)
    if name and name != pipeline.name:
        _audit(db, member, "pipeline.renamed", pipeline.id, {"from": pipeline.name, "to": name})
        pipeline.name = name
    if make_default and not pipeline.is_default:
        for other in db.scalars(
            select(Pipeline).where(
                Pipeline.organization_id == member.organization.id, Pipeline.is_default
            )
        ):
            other.is_default = False
        db.flush()  # only one default may exist at a time
        pipeline.is_default = True
        _audit(db, member, "pipeline.made_default", pipeline.id, {"name": pipeline.name})
    db.commit()


def delete_pipeline(db: Session, member: MemberContext, pipeline_id: uuid.UUID) -> None:
    pipeline = _org_pipeline(db, member, pipeline_id)
    if pipeline.is_default:
        raise AppError("PIPELINE_IS_DEFAULT", "Make another pipeline the default first.", 409)
    has_leads = db.scalar(select(func.count(Lead.id)).where(Lead.pipeline_id == pipeline.id))
    if has_leads:
        raise AppError(
            "PIPELINE_NOT_EMPTY",
            f"This pipeline still has {has_leads} lead(s). Move or delete them first.",
            409,
        )
    _audit(db, member, "pipeline.deleted", pipeline.id, {"name": pipeline.name})
    db.delete(pipeline)
    db.commit()


def _check_unique_name(pipeline: Pipeline, name: str, ignore_id: uuid.UUID | None = None) -> None:
    for stage in pipeline.stages:
        if stage.id != ignore_id and stage.name.strip().lower() == name.strip().lower():
            raise AppError(
                "STAGE_NAME_TAKEN",
                "Another stage already has this name.",
                409,
                {"name": "Already used"},
            )


def add_stage(
    db: Session, member: MemberContext, pipeline_id: uuid.UUID, name: str, color: str
) -> None:
    pipeline = _org_pipeline(db, member, pipeline_id)
    _check_unique_name(pipeline, name)
    open_stages = [s for s in pipeline.stages if not s.is_terminal]
    stage = PipelineStage(
        organization_id=member.organization.id,
        pipeline_id=pipeline.id,
        name=name,
        kind="open",
        color=color,
        position=len(pipeline.stages) + 1,
    )
    db.add(stage)
    db.flush()
    db.refresh(pipeline)
    _renumber(db, pipeline, [*open_stages, stage])
    _audit(db, member, "pipeline.stage_added", pipeline.id, {"stage": name})
    db.commit()


def update_stage(
    db: Session, member: MemberContext, stage_id: uuid.UUID, name: str | None, color: str | None
) -> None:
    stage = _org_stage(db, member, stage_id)
    if name and name != stage.name:
        _check_unique_name(stage.pipeline, name, ignore_id=stage.id)
        _audit(
            db,
            member,
            "pipeline.stage_renamed",
            stage.pipeline_id,
            {"from": stage.name, "to": name},
        )
        stage.name = name
    if color:
        stage.color = color
    db.commit()


def reorder_stages(
    db: Session, member: MemberContext, pipeline_id: uuid.UUID, stage_ids: list[uuid.UUID]
) -> None:
    pipeline = _org_pipeline(db, member, pipeline_id)
    open_stages = {s.id: s for s in pipeline.stages if not s.is_terminal}
    if len(stage_ids) != len(set(stage_ids)) or set(stage_ids) != set(open_stages):
        raise AppError(
            "VALIDATION_ERROR",
            "Send every open stage of this pipeline exactly once (Won and Lost always stay last).",
            422,
        )
    _renumber(db, pipeline, [open_stages[i] for i in stage_ids])
    _audit(db, member, "pipeline.stages_reordered", pipeline.id, {})
    db.commit()


def delete_stage(db: Session, member: MemberContext, stage_id: uuid.UUID) -> None:
    stage = _org_stage(db, member, stage_id)
    if stage.is_terminal:
        raise AppError("STAGE_REQUIRED", "Won and Lost stages can't be deleted.", 409)
    pipeline = stage.pipeline
    open_stages = [s for s in pipeline.stages if not s.is_terminal]
    if len(open_stages) <= 1:
        raise AppError("STAGE_REQUIRED", "A pipeline needs at least one open stage.", 409)
    count = db.scalar(select(func.count(Lead.id)).where(Lead.stage_id == stage.id))
    if count:
        raise AppError(
            "STAGE_NOT_EMPTY",
            f"{count} lead(s) are in {stage.name}. Move them to another stage first.",
            409,
        )
    _audit(db, member, "pipeline.stage_deleted", pipeline.id, {"stage": stage.name})
    db.delete(stage)
    db.flush()
    db.refresh(pipeline)
    _renumber(db, pipeline, [s for s in pipeline.stages if not s.is_terminal])
    db.commit()
