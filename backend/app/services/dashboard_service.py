"""Dashboard numbers (Phase 9). Every number is one SQL aggregate.

Definitions (also shown as help text on the page):
- New leads:        created in the period (archived leads are left out).
- Qualified:        new leads in the period with a score of 60 or more.
- Won / Lost:       leads moved to a Won / Lost stage in the period (leads.closed_at).
- Conversion rate:  won ÷ (won + lost) in the period.
- Won value:        deal value (or budget) of the leads won in the period.
- Awaiting contact: open leads nobody has contacted yet (right now, no comparison).
- Upcoming meetings: not cancelled, in the next 7 days (right now).
"Previous period" is the same length just before. Sales Agents (dashboard.view =
assigned) see only their own leads; everyone else sees the whole organization.
Results are cached for 30 seconds per person and period (Redis), when Redis is up.
"""

import logging
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import redis
from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.context import MemberContext
from app.models import (
    Activity,
    AITask,
    Conversation,
    Lead,
    LeadQualification,
    Meeting,
    OrganizationMembership,
    Pipeline,
    PipelineStage,
    User,
    Workflow,
    WorkflowRun,
)
from app.schemas.dashboard import (
    ActivityItem,
    AiBlock,
    DashboardOverview,
    FailureItem,
    Kpi,
    NextActionItem,
    SourcePoint,
    StagePoint,
    WeekPoint,
    WorkflowBlock,
)
from app.services import next_action_service

logger = logging.getLogger(__name__)
RANGES = {"7d": 7, "30d": 30, "90d": 90, "365d": 365}
QUALIFIED_SCORE = 60
CACHE_SECONDS = 30


def _pct(current: float, previous: float) -> float | None:
    if previous == 0:
        return None
    return round((current - previous) / previous * 100, 1)


def _lead_scope(member: MemberContext) -> list[Any]:
    conditions: list[Any] = [
        Lead.organization_id == member.organization.id,
        Lead.archived_at.is_(None),
    ]
    if member.scope("dashboard.view") != "all":
        conditions.append(Lead.owner_membership_id == member.membership.id)
    return conditions


def _count(db: Session, query: Select[Any]) -> int:
    return int(db.scalar(query) or 0)


def _period_numbers(
    db: Session, scope: list[Any], start: datetime, end: datetime
) -> dict[str, float]:
    created = and_(Lead.created_at >= start, Lead.created_at < end)
    closed = and_(Lead.closed_at >= start, Lead.closed_at < end)
    row = db.execute(
        select(
            func.count().filter(created),
            func.count().filter(created, Lead.score >= QUALIFIED_SCORE),
            func.count().filter(closed, PipelineStage.kind == "won"),
            func.count().filter(closed, PipelineStage.kind == "lost"),
            func.coalesce(
                func.sum(func.coalesce(Lead.deal_value, Lead.budget_amount)).filter(
                    closed, PipelineStage.kind == "won"
                ),
                0,
            ),
        )
        .select_from(Lead)
        .join(PipelineStage, PipelineStage.id == Lead.stage_id)
        .where(*scope)
    ).one()
    new, qualified, won, lost, value = row
    return {
        "new_leads": float(new),
        "qualified": float(qualified),
        "won": float(won),
        "lost": float(lost),
        "won_value": float(value or 0),
        "conversion_rate": round(won / (won + lost) * 100, 1) if (won + lost) else 0.0,
    }


def _weekly(db: Session, scope: list[Any], tz: str, today: date) -> list[WeekPoint]:
    this_monday = today - timedelta(days=today.weekday())
    first = this_monday - timedelta(weeks=11)
    start = datetime.combine(first, datetime.min.time(), ZoneInfo(tz))

    def week(column: Any) -> Any:
        return func.date_trunc("week", func.timezone(tz, column))

    new_rows = db.execute(
        select(
            week(Lead.created_at).label("w"),
            func.count(),
            func.count().filter(Lead.score >= QUALIFIED_SCORE),
        )
        .where(*scope, Lead.created_at >= start)
        .group_by("w")
    ).all()
    won_rows = db.execute(
        select(week(Lead.closed_at).label("w"), func.count())
        .join(PipelineStage, PipelineStage.id == Lead.stage_id)
        .where(*scope, Lead.closed_at >= start, PipelineStage.kind == "won")
        .group_by("w")
    ).all()
    new_by = {r[0].date(): (int(r[1]), int(r[2])) for r in new_rows}
    won_by = {r[0].date(): int(r[1]) for r in won_rows}
    points = []
    for i in range(12):
        monday = first + timedelta(weeks=i)
        n, q = new_by.get(monday, (0, 0))
        points.append(WeekPoint(week_start=monday, new=n, qualified=q, won=won_by.get(monday, 0)))
    return points


def _pipeline(
    db: Session, member: MemberContext, scope: list[Any]
) -> tuple[str | None, list[StagePoint]]:
    pipeline = db.scalar(
        select(Pipeline)
        .where(Pipeline.organization_id == member.organization.id)
        .order_by(Pipeline.is_default.desc(), Pipeline.position)
        .limit(1)
    )
    if pipeline is None:
        return None, []
    rows = dict(
        (stage_id, (int(count), float(value or 0)))
        for stage_id, count, value in db.execute(
            select(
                Lead.stage_id,
                func.count(),
                func.sum(func.coalesce(Lead.deal_value, Lead.budget_amount)),
            )
            .where(*scope, Lead.pipeline_id == pipeline.id)
            .group_by(Lead.stage_id)
        ).all()
    )
    stages = db.scalars(
        select(PipelineStage)
        .where(PipelineStage.pipeline_id == pipeline.id)
        .order_by(PipelineStage.position)
    )
    return pipeline.name, [
        StagePoint(
            stage_id=s.id,
            name=s.name,
            kind=s.kind,
            color=s.color,
            count=rows.get(s.id, (0, 0.0))[0],
            value=rows.get(s.id, (0, 0.0))[1],
        )
        for s in stages
    ]


def _sources(db: Session, scope: list[Any], start: datetime, end: datetime) -> list[SourcePoint]:
    rows = db.execute(
        select(Lead.source, func.count())
        .where(*scope, Lead.created_at >= start, Lead.created_at < end)
        .group_by(Lead.source)
        .order_by(func.count().desc())
    ).all()
    return [SourcePoint(source=s, count=int(c)) for s, c in rows]


def _activity(db: Session, scope: list[Any]) -> list[ActivityItem]:
    rows = db.execute(
        select(Activity, Lead.full_name, User.full_name)
        .join(Lead, Lead.id == Activity.lead_id)
        .outerjoin(
            OrganizationMembership, OrganizationMembership.id == Activity.actor_membership_id
        )
        .outerjoin(User, User.id == OrganizationMembership.user_id)
        .where(*scope)
        .order_by(Activity.created_at.desc())
        .limit(8)
    ).all()
    return [
        ActivityItem(
            lead_id=a.lead_id,
            lead_name=lead_name,
            summary=a.summary,
            actor=actor or ("AI" if a.actor_type == "ai" else None),
            type=a.type,
            created_at=a.created_at,
        )
        for a, lead_name, actor in rows
    ]


def _ai(
    db: Session, member: MemberContext, scope: list[Any], start: datetime, end: datetime
) -> AiBlock:
    row = db.execute(
        select(
            func.count(),
            func.count().filter(AITask.status == "succeeded"),
            func.count().filter(AITask.status == "needs_review"),
            func.count().filter(AITask.status == "failed"),
            func.avg(AITask.duration_ms),
        ).where(
            AITask.organization_id == member.organization.id,
            AITask.created_at >= start,
            AITask.created_at < end,
        )
    ).one()
    qualified = _count(
        db,
        select(func.count(func.distinct(LeadQualification.lead_id)))
        .join(Lead, Lead.id == LeadQualification.lead_id)
        .where(*scope, LeadQualification.created_at >= start, LeadQualification.created_at < end),
    )
    return AiBlock(
        tasks=int(row[0]),
        succeeded=int(row[1]),
        needs_review=int(row[2]),
        failed=int(row[3]),
        avg_duration_ms=int(row[4]) if row[4] is not None else None,
        qualified_leads=qualified,
    )


def _workflows(
    db: Session, member: MemberContext, start: datetime, end: datetime
) -> WorkflowBlock | None:
    if member.scope("workflows.view_runs") != "all":
        return None
    base = [WorkflowRun.organization_id == member.organization.id, WorkflowRun.is_test.is_(False)]
    in_period = and_(WorkflowRun.started_at >= start, WorkflowRun.started_at < end)
    row = db.execute(
        select(
            func.count().filter(in_period),
            func.count().filter(in_period, WorkflowRun.status == "completed"),
            func.count().filter(in_period, WorkflowRun.status == "failed"),
            func.count().filter(WorkflowRun.status == "failed"),
            func.count().filter(WorkflowRun.status == "waiting_for_approval"),
        ).where(*base)
    ).one()
    failures = db.execute(
        select(
            WorkflowRun.id,
            Workflow.name,
            Lead.full_name,
            WorkflowRun.error_summary,
            WorkflowRun.started_at,
        )
        .join(Workflow, Workflow.id == WorkflowRun.workflow_id)
        .outerjoin(Lead, Lead.id == WorkflowRun.lead_id)
        .where(*base, WorkflowRun.status == "failed")
        .order_by(WorkflowRun.started_at.desc())
        .limit(5)
    ).all()
    return WorkflowBlock(
        runs=int(row[0]),
        completed=int(row[1]),
        failed=int(row[2]),
        failed_open=int(row[3]),
        waiting_for_approval=int(row[4]),
        recent_failures=[
            FailureItem(
                run_id=r[0], workflow_name=r[1], lead_name=r[2], error_summary=r[3], started_at=r[4]
            )
            for r in failures
        ],
    )


def _next_actions(db: Session, scope: list[Any], now: datetime) -> list[NextActionItem]:
    """The most urgent suggestions in scope (rules only: see next_action_service)."""
    waiting = select(Conversation.lead_id).where(Conversation.needs_response.is_(True))
    candidates = list(
        db.scalars(
            select(Lead)
            .join(PipelineStage, PipelineStage.id == Lead.stage_id)
            .where(
                *scope,
                PipelineStage.kind == "open",
                or_(
                    Lead.possible_duplicate_of_id.is_not(None),
                    Lead.qualification_status == "needs_review",
                    Lead.id.in_(waiting),
                    Lead.next_follow_up_at < now + timedelta(hours=24),
                    Lead.owner_membership_id.is_(None),
                    Lead.last_contacted_at.is_(None),
                ),
            )
            .order_by(Lead.last_activity_at)
            .limit(100)
        ).unique()
    )
    actions = next_action_service.for_leads(db, candidates, now)
    ranked = sorted(
        (
            (lead, action)
            for lead in candidates
            if (action := actions.get(lead.id)) is not None and action.tone != "ai"
        ),
        key=lambda pair: (next_action_service.TONE_RANK[pair[1].tone], pair[0].last_activity_at),
    )
    return [
        NextActionItem(
            lead_id=lead.id,
            lead_name=lead.full_name,
            owner_name=lead.owner.user.full_name if lead.owner else None,
            action=action,
        )
        for lead, action in ranked[:6]
    ]


def _snapshot(
    db: Session, member: MemberContext, scope: list[Any], now: datetime
) -> dict[str, float]:
    total = _count(db, select(func.count()).select_from(Lead).where(*scope))
    awaiting = _count(
        db,
        select(func.count())
        .select_from(Lead)
        .join(PipelineStage, PipelineStage.id == Lead.stage_id)
        .where(*scope, PipelineStage.kind == "open", Lead.last_contacted_at.is_(None)),
    )
    meetings = (
        select(func.count())
        .select_from(Meeting)
        .where(
            Meeting.organization_id == member.organization.id,
            Meeting.status != "cancelled",
            Meeting.starts_at >= now,
            Meeting.starts_at < now + timedelta(days=7),
        )
    )
    if member.scope("dashboard.view") != "all":
        meetings = meetings.outerjoin(Lead, Lead.id == Meeting.lead_id).where(
            or_(
                Meeting.host_membership_id == member.membership.id,
                Lead.owner_membership_id == member.membership.id,
            )
        )
    return {
        "total_leads": total,
        "awaiting_contact": awaiting,
        "upcoming_meetings": _count(db, meetings),
    }


def _cache() -> redis.Redis | None:
    settings = get_settings()
    if settings.app_env == "test":
        return None
    try:
        return redis.Redis.from_url(
            settings.redis_url, socket_timeout=0.5, socket_connect_timeout=0.5
        )
    except redis.RedisError:
        return None


def overview(
    db: Session, member: MemberContext, range_key: str, now: datetime | None = None
) -> DashboardOverview:
    cache = _cache() if now is None else None
    key = f"relay:dashboard:{member.organization.id}:{member.membership.id}:{range_key}"
    if cache is not None:
        try:
            hit = cache.get(key)
            if hit:
                return DashboardOverview.model_validate_json(hit)
        except redis.RedisError:
            cache = None
    result = _compute(db, member, range_key, now or datetime.now(UTC))
    if cache is not None:
        try:
            cache.setex(key, CACHE_SECONDS, result.model_dump_json())
        except redis.RedisError:
            logger.info("Dashboard cache unavailable")
    return result


def _compute(
    db: Session, member: MemberContext, range_key: str, now: datetime
) -> DashboardOverview:
    days = RANGES[range_key]
    tz = member.organization.timezone
    end = now
    start = end - timedelta(days=days)
    previous_start = start - timedelta(days=days)
    scope = _lead_scope(member)
    current = _period_numbers(db, scope, start, end)
    previous = _period_numbers(db, scope, previous_start, start)
    snap = _snapshot(db, member, scope, now)

    def kpi(key: str, label: str, unit: str) -> Kpi:
        return Kpi(
            key=key,
            label=label,
            value=current[key],
            previous=previous[key],
            delta_pct=_pct(current[key], previous[key]),
            unit=unit,  # type: ignore[arg-type]
        )

    def snapshot(key: str, label: str) -> Kpi:
        return Kpi(
            key=key, label=label, value=snap[key], previous=None, delta_pct=None, unit="count"
        )

    kpis = [
        snapshot("total_leads", "Total leads"),
        kpi("new_leads", "New leads", "count"),
        kpi("qualified", "Qualified (score ≥ 60)", "count"),
        snapshot("awaiting_contact", "Awaiting contact"),
        kpi("won", "Won", "count"),
        kpi("lost", "Lost", "count"),
        kpi("conversion_rate", "Conversion rate", "percent"),
        kpi("won_value", "Won value", "pkr"),
        snapshot("upcoming_meetings", "Meetings (next 7 days)"),
    ]
    pipeline_name, pipeline = _pipeline(db, member, scope)
    return DashboardOverview(
        range=range_key,  # type: ignore[arg-type]
        period_start=start,
        period_end=end,
        scope="all" if member.scope("dashboard.view") == "all" else "assigned",
        timezone=tz,
        currency=member.organization.currency,
        kpis=kpis,
        weekly=_weekly(db, scope, tz, now.astimezone(ZoneInfo(tz)).date()),
        pipeline_name=pipeline_name,
        pipeline=pipeline,
        sources=_sources(db, scope, start, end),
        recent_activity=_activity(db, scope),
        ai=_ai(db, member, scope, start, end),
        workflows=_workflows(db, member, start, end),
        next_actions=_next_actions(db, scope, now),
        generated_at=now,
    )


def to_csv(data: DashboardOverview) -> str:
    """A simple CSV export of what the dashboard shows."""
    import csv
    import io

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        ["Relay dashboard", data.range, data.period_start.date(), data.period_end.date()]
    )
    writer.writerow([])
    writer.writerow(["Metric", "Value", "Previous period", "Change %"])
    for k in data.kpis:
        writer.writerow(
            [
                k.label,
                k.value,
                "" if k.previous is None else k.previous,
                "" if k.delta_pct is None else k.delta_pct,
            ]
        )
    writer.writerow([])
    writer.writerow(["Week starting", "New", "Qualified", "Won"])
    for w in data.weekly:
        writer.writerow([w.week_start, w.new, w.qualified, w.won])
    writer.writerow([])
    writer.writerow(["Stage", "Leads", f"Value ({data.currency})"])
    for s in data.pipeline:
        writer.writerow([s.name, s.count, s.value])
    writer.writerow([])
    writer.writerow(["Source", "New leads"])
    for src in data.sources:
        writer.writerow([src.source, src.count])
    return out.getvalue()
