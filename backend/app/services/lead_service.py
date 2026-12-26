"""Leads: list, view, create, edit, assign, stage, archive, delete, bulk, export.

Visibility (decision D3 + plan Part 6.3):
- Owner, Admin, Sales Manager: every lead in the organization.
- Sales Agent: only leads assigned to them ("assigned" scope). A lead they add
  is assigned to them automatically, otherwise they couldn't see it.

A lead the member may not see behaves exactly like a lead that doesn't exist
(404), whether it belongs to a colleague or to another organization.
"""

import csv
import io
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core.context import MemberContext
from app.core.errors import AppError
from app.core.queries import escape_like
from app.models import (
    Activity,
    Inquiry,
    Lead,
    Note,
    OrganizationMembership,
    Pipeline,
    PipelineStage,
)
from app.schemas.leads import (
    SOURCE_LABELS,
    ActivityOut,
    BulkAction,
    BulkResult,
    DuplicateMatch,
    InquiryOut,
    LeadCounts,
    LeadCreate,
    LeadDetail,
    LeadFilters,
    LeadListItem,
    LeadPermissions,
    LeadRef,
    LeadUpdate,
    MemberRef,
    NextAction,
    NoteOut,
    PipelineOut,
    StageOut,
)
from app.services import activity_service, audit_service, event_service, next_action_service
from app.services.deduplication_service import InquiryInput, MatchedBy, capture, find_matches
from app.services.normalization import normalize_email, normalize_phone, parse_budget

MAX_EXPORT_ROWS = 10_000
SORT_COLUMNS = {
    "created_at": Lead.created_at,
    "last_activity_at": Lead.last_activity_at,
    "full_name": Lead.full_name,
    "score": Lead.score,
}


def utcnow() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------- permissions


def _sees_all(member: MemberContext) -> bool:
    return member.scope("leads.view") == "all"


def visible(query: Select[Any], member: MemberContext) -> Select[Any]:
    """Limit a query on Lead to what this member may see."""
    query = query.where(Lead.organization_id == member.organization.id)
    if not _sees_all(member):
        query = query.where(Lead.owner_membership_id == member.membership.id)
    return query


def _owns(member: MemberContext, lead: Lead) -> bool:
    return lead.owner_membership_id == member.membership.id


def _allowed(member: MemberContext, permission: str, lead: Lead) -> bool:
    scope = member.scope(permission)
    return scope == "all" or (scope == "assigned" and _owns(member, lead))


def _require(member: MemberContext, permission: str, lead: Lead) -> None:
    if not _allowed(member, permission, lead):
        raise AppError("PERMISSION_DENIED", "You don't have permission to do this.", 403)


def lead_permissions(member: MemberContext, lead: Lead) -> LeadPermissions:
    return LeadPermissions(
        can_edit=_allowed(member, "leads.edit", lead),
        can_assign=member.scope("leads.assign") == "all",
        can_move_stage=_allowed(member, "pipeline.move_stage", lead),
        can_archive=member.scope("leads.archive") == "all",
        can_delete=member.scope("leads.delete") == "all",
    )


def get_lead(db: Session, member: MemberContext, lead_id: uuid.UUID) -> Lead:
    lead = db.scalar(visible(select(Lead), member).where(Lead.id == lead_id))
    if lead is None:
        raise AppError("LEAD_NOT_FOUND", "Lead not found.", 404)
    return lead


def _active_member(
    db: Session, member: MemberContext, membership_id: uuid.UUID
) -> OrganizationMembership:
    target = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.id == membership_id,
            OrganizationMembership.organization_id == member.organization.id,
            OrganizationMembership.status == "active",
        )
    )
    if target is None:
        raise AppError(
            "MEMBER_NOT_FOUND",
            "Choose an active member of your organization.",
            422,
            {"owner_membership_id": "Not an active member"},
        )
    return target


# ---------------------------------------------------------------- reading


def _stage_out(stage: PipelineStage) -> StageOut:
    return StageOut(
        id=stage.id,
        name=stage.name,
        kind=stage.kind,
        color=stage.color,
        position=stage.position,  # type: ignore[arg-type]
    )


def _member_ref(membership: OrganizationMembership | None) -> MemberRef | None:
    if membership is None:
        return None
    return MemberRef(membership_id=membership.id, full_name=membership.user.full_name)


def to_list_item(lead: Lead, next_action: NextAction | None = None) -> LeadListItem:
    return LeadListItem(
        id=lead.id,
        full_name=lead.full_name,
        email=lead.email,
        phone=lead.phone,
        company_name=lead.company_name,
        source=lead.source,  # type: ignore[arg-type]
        stage=_stage_out(lead.stage),
        score=lead.score,
        priority=lead.priority,  # type: ignore[arg-type]
        qualification_status=lead.qualification_status,
        owner=_member_ref(lead.owner),
        last_activity_at=lead.last_activity_at,
        last_activity_summary=lead.last_activity_summary,
        created_at=lead.created_at,
        archived_at=lead.archived_at,
        next_action=next_action,
    )


def _money(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def to_detail(db: Session, member: MemberContext, lead: Lead) -> LeadDetail:
    pipeline = db.get(Pipeline, lead.pipeline_id)
    assert pipeline is not None  # noqa: S101 - FK guarantees it
    inquiry_count = db.scalar(
        select(func.count()).select_from(Inquiry).where(Inquiry.lead_id == lead.id)
    )
    note_count = db.scalar(select(func.count()).select_from(Note).where(Note.lead_id == lead.id))
    duplicate: LeadRef | None = None
    if lead.possible_duplicate_of_id:
        other = db.scalar(
            visible(select(Lead), member).where(Lead.id == lead.possible_duplicate_of_id)
        )
        if other is not None:
            duplicate = LeadRef(id=other.id, full_name=other.full_name)
    return LeadDetail(
        **to_list_item(lead, next_action_service.for_leads(db, [lead]).get(lead.id)).model_dump(),
        first_name=lead.first_name,
        last_name=lead.last_name,
        location=lead.location,
        interest=lead.interest,
        budget_amount=_money(lead.budget_amount),
        budget_currency=lead.budget_currency,
        budget_text=lead.budget_text,
        timeline_text=lead.timeline_text,
        requirements=lead.requirements,
        deal_value=_money(lead.deal_value),
        lost_reason=lead.lost_reason,
        lost_details=lead.lost_details,
        version=lead.version,
        next_follow_up_at=lead.next_follow_up_at,
        next_follow_up_note=lead.next_follow_up_note,
        last_contacted_at=lead.last_contacted_at,
        possible_duplicate_of=duplicate,
        inquiry_count=int(inquiry_count or 0),
        note_count=int(note_count or 0),
        pipeline=PipelineOut(
            id=pipeline.id, name=pipeline.name, stages=[_stage_out(s) for s in pipeline.stages]
        ),
        permissions=lead_permissions(member, lead),
    )


def _apply_filters(query: Select[Any], member: MemberContext, filters: LeadFilters) -> Select[Any]:
    query = visible(query, member)
    if filters.view == "archived":
        query = query.where(Lead.archived_at.is_not(None))
    else:
        query = query.where(Lead.archived_at.is_(None))
    if filters.view == "mine":
        query = query.where(Lead.owner_membership_id == member.membership.id)
    elif filters.view == "unassigned":
        query = query.where(Lead.owner_membership_id.is_(None))
    elif filters.view == "needs_review":
        query = query.where(
            or_(
                Lead.qualification_status == "needs_review",
                Lead.possible_duplicate_of_id.is_not(None),
            )
        )

    if filters.q:
        pattern = f"%{escape_like(filters.q.lower())}%"
        searchable = func.lower(
            Lead.full_name
            + " "
            + func.coalesce(Lead.email_normalized, "")
            + " "
            + func.coalesce(Lead.company_name, "")
            + " "
            + func.coalesce(Lead.phone, "")
        )
        digits = "".join(ch for ch in filters.q if ch.isdigit())
        conditions = [searchable.like(pattern, escape="\\")]
        if len(digits) >= 4:  # "0300 1234" finds +923001234567
            conditions.append(Lead.phone_e164.like(f"%{digits.lstrip('0')}%"))
        query = query.where(or_(*conditions))
    if filters.stage:
        query = query.where(Lead.stage_id.in_(filters.stage))
    if filters.priority:
        query = query.where(Lead.priority.in_(filters.priority))
    if filters.source:
        query = query.where(Lead.source.in_(filters.source))
    if filters.owner:
        ids = [uuid.UUID(v) for v in filters.owner if v != "unassigned"]
        owner_conditions = []
        if ids:
            owner_conditions.append(Lead.owner_membership_id.in_(ids))
        if "unassigned" in filters.owner:
            owner_conditions.append(Lead.owner_membership_id.is_(None))
        query = query.where(or_(*owner_conditions))
    zone = ZoneInfo(member.organization.timezone)
    if filters.created_from:
        query = query.where(
            Lead.created_at >= datetime.combine(filters.created_from, time.min, zone)
        )
    if filters.created_to:
        end = datetime.combine(filters.created_to, time.min, zone) + timedelta(days=1)
        query = query.where(Lead.created_at < end)
    return query


def list_leads(
    db: Session,
    member: MemberContext,
    filters: LeadFilters,
    *,
    sort: str,
    order: str,
    page: int,
    page_size: int,
) -> tuple[list[Lead], int]:
    base = _apply_filters(select(Lead), member, filters)
    total = db.scalar(select(func.count()).select_from(base.with_only_columns(Lead.id).subquery()))
    column = SORT_COLUMNS[sort]
    ordering = column.asc().nulls_last() if order == "asc" else column.desc().nulls_last()
    rows = db.scalars(
        base.order_by(ordering, Lead.id).offset((page - 1) * page_size).limit(page_size)
    ).unique()
    return list(rows), int(total or 0)


def counts(db: Session, member: MemberContext) -> LeadCounts:
    base = visible(select(Lead.id), member)
    active = base.where(Lead.archived_at.is_(None))

    def count(query: Select[Any]) -> int:
        return int(db.scalar(select(func.count()).select_from(query.subquery())) or 0)

    return LeadCounts(
        all=count(active),
        mine=count(active.where(Lead.owner_membership_id == member.membership.id)),
        unassigned=count(active.where(Lead.owner_membership_id.is_(None))),
        needs_review=count(
            active.where(
                or_(
                    Lead.qualification_status == "needs_review",
                    Lead.possible_duplicate_of_id.is_not(None),
                )
            )
        ),
        archived=count(base.where(Lead.archived_at.is_not(None))),
    )


# ---------------------------------------------------------------- creating


def duplicate_check(
    db: Session, member: MemberContext, email: str | None, phone: str | None
) -> DuplicateMatch | None:
    """Live warning for the Add lead drawer: does this person already exist?"""
    email_n = normalize_email(email)
    phone_n = normalize_phone(phone, member.organization.default_phone_region)
    by_email, by_phone = find_matches(db, member.organization.id, email_n, phone_n)
    match = by_email or by_phone
    if match is None:
        return None
    can_see = _sees_all(member) or _owns(member, match)
    return DuplicateMatch(
        matched_by="email" if by_email else "phone",
        lead_id=match.id if can_see else None,
        full_name=match.full_name if can_see else None,
        stage_name=match.stage.name if can_see else None,
        owner_name=match.owner.user.full_name if match.owner else None,
    )


def create_lead(
    db: Session, member: MemberContext, body: LeadCreate
) -> tuple[Lead, bool, MatchedBy, str]:
    owner_id = body.owner_membership_id
    if member.scope("leads.assign") != "all":
        owner_id = member.membership.id  # agents' new leads are theirs
    elif owner_id is not None:
        _active_member(db, member, owner_id)

    result = capture(
        db,
        member.organization,
        InquiryInput(
            first_name=body.first_name,
            last_name=body.last_name or None,
            email=str(body.email) if body.email else None,
            phone=body.phone or None,
            source=body.source,
            company_name=body.company_name or None,
            budget_text=body.budget or None,
            location=body.location or None,
            message=body.requirements or None,
            requirements=body.requirements or None,
            consent=False,
            raw_payload=body.model_dump(mode="json"),
            created_by_membership_id=member.membership.id,
            owner_membership_id=owner_id,
            stage_id=body.stage_id,
        ),
    )
    lead = result.lead
    if result.created and owner_id is not None:
        _record_assignment(db, member, lead, owner_id, previous=None)
    db.commit()
    db.refresh(lead)
    if result.created:
        message = "Lead created."
    elif _sees_all(member) or _owns(member, lead):
        message = (
            f"{lead.full_name} already existed (matched by {result.matched_by}). "
            "Added as a new inquiry on that lead."
        )
    else:
        owner = lead.owner.user.full_name if lead.owner else "a colleague"
        message = (
            f"This person is already a lead assigned to {owner}. "
            "Your details were added to that lead."
        )
    return lead, result.created, result.matched_by, message


# ---------------------------------------------------------------- changing


def _record_assignment(
    db: Session,
    member: MemberContext,
    lead: Lead,
    owner_id: uuid.UUID | None,
    previous: uuid.UUID | None,
) -> None:
    owner = db.get(OrganizationMembership, owner_id) if owner_id else None
    name = owner.user.full_name if owner else None
    activity_service.record(
        db,
        lead,
        activity_type="assigned" if owner else "unassigned",
        summary=f"Assigned to {name} by {member.user.full_name}"
        if owner
        else f"Unassigned by {member.user.full_name}",
        actor_membership_id=member.membership.id,
        details={
            "from": str(previous) if previous else None,
            "to": str(owner_id) if owner_id else None,
        },
    )
    event_service.emit(
        db,
        member.organization.id,
        "lead.assigned",
        {"lead_id": str(lead.id), "owner_membership_id": str(owner_id) if owner_id else None},
    )
    if owner is not None and owner.id != member.membership.id:
        event_service.notify(
            db,
            organization_id=member.organization.id,
            recipient_membership_id=owner.id,
            notification_type="lead.assigned",
            title="New lead assigned to you",
            body=lead.full_name,
            link=f"/leads/{lead.id}",
        )


def _change_stage(
    db: Session,
    member: MemberContext,
    lead: Lead,
    stage_id: uuid.UUID,
    lost_reason: str | None,
    reopen: bool,
    lost_details: str | None = None,
) -> None:
    """Move a lead to another stage; the rules live in pipeline_service."""
    from app.services import pipeline_service

    if stage_id == lead.stage_id:
        return
    target = db.scalar(
        select(PipelineStage).where(
            PipelineStage.id == stage_id, PipelineStage.organization_id == lead.organization_id
        )
    )
    if target is None:
        raise AppError(
            "STAGE_NOT_FOUND",
            "That stage isn't part of this lead's pipeline.",
            422,
            {"stage_id": "Unknown stage"},
        )
    pipeline_service.apply_stage_change(
        db,
        member,
        lead,
        target,
        lost_reason=lost_reason,
        lost_details=lost_details,
        reopen=reopen,
    )


EDITABLE_FIELDS = (
    "first_name",
    "last_name",
    "company_name",
    "source",
    "location",
    "interest",
    "timeline_text",
    "requirements",
    "next_follow_up_note",
)
FIELD_LABELS = {
    "first_name": "first name",
    "last_name": "last name",
    "email": "email",
    "phone": "phone",
    "company_name": "company",
    "source": "source",
    "budget": "budget",
    "location": "location",
    "interest": "interest",
    "timeline_text": "timeline",
    "requirements": "requirements",
    "deal_value": "deal value",
    "priority": "priority",
    "next_follow_up_at": "next follow-up",
    "next_follow_up_note": "follow-up note",
}


def update_lead(db: Session, member: MemberContext, lead_id: uuid.UUID, body: LeadUpdate) -> Lead:
    lead = get_lead(db, member, lead_id)
    data = body.model_dump(exclude_unset=True)
    reopen = bool(data.pop("reopen", False))
    lost_reason = data.pop("lost_reason", None)
    lost_details = data.pop("lost_details", None)

    if "owner_membership_id" in data:
        new_owner = data.pop("owner_membership_id")
        if new_owner != lead.owner_membership_id:
            if member.scope("leads.assign") != "all":
                raise AppError(
                    "PERMISSION_DENIED", "You don't have permission to reassign leads.", 403
                )
            if new_owner is not None:
                _active_member(db, member, new_owner)
            previous = lead.owner_membership_id
            lead.owner_membership_id = new_owner
            _record_assignment(db, member, lead, new_owner, previous)

    if "stage_id" in data:
        stage_id = data.pop("stage_id")
        if stage_id is not None and stage_id != lead.stage_id:
            _require(member, "pipeline.move_stage", lead)
            _change_stage(db, member, lead, stage_id, lost_reason, reopen, lost_details)

    changed: list[str] = []
    if data:
        _require(member, "leads.edit", lead)
    if "first_name" in data and not data["first_name"]:
        raise AppError(
            "VALIDATION_ERROR", "First name is required.", 422, {"first_name": "Required"}
        )
    for field in EDITABLE_FIELDS:
        if field not in data:
            continue
        value = data[field] if field == "source" else (data[field] or None)
        if field == "source" and value is None:
            continue  # the source can be changed but not emptied
        if getattr(lead, field) != value:
            setattr(lead, field, value)
            changed.append(field)
    if "email" in data:
        email = str(data["email"]) if data["email"] else None
        email_n = normalize_email(email)
        if email_n != lead.email_normalized:
            if email_n:
                clash = db.scalar(
                    select(Lead.id).where(
                        Lead.organization_id == lead.organization_id,
                        Lead.email_normalized == email_n,
                        Lead.id != lead.id,
                    )
                )
                if clash:
                    raise AppError(
                        "DUPLICATE_EMAIL",
                        "Another lead already has this email.",
                        409,
                        {"email": "Another lead already has this email."},
                    )
            lead.email, lead.email_normalized = email, email_n
            changed.append("email")
    if "phone" in data:
        phone = data["phone"] or None
        if phone != lead.phone:
            lead.phone = phone
            lead.phone_e164 = normalize_phone(phone, member.organization.default_phone_region)
            changed.append("phone")
    if "budget" in data:
        text = data["budget"] or None
        if text != lead.budget_text:
            lead.budget_text = text
            lead.budget_amount = parse_budget(text)
            changed.append("budget")
    if "deal_value" in data:
        value = Decimal(str(data["deal_value"])) if data["deal_value"] is not None else None
        if value != lead.deal_value:
            lead.deal_value = value
            changed.append("deal_value")
    if "priority" in data and data["priority"] != lead.priority:
        old = lead.priority
        lead.priority = data["priority"]
        activity_service.record(
            db,
            lead,
            activity_type="priority_changed",
            summary=(
                f"Priority changed: {(old or 'none').title()} → "
                f"{(data['priority'] or 'none').title()}"
            ),
            actor_membership_id=member.membership.id,
        )
        event_service.emit(
            db,
            member.organization.id,
            "lead.priority_changed",
            {"lead_id": str(lead.id), "from": old, "to": data["priority"]},
        )
    if "next_follow_up_at" in data and data["next_follow_up_at"] != lead.next_follow_up_at:
        lead.next_follow_up_at = data["next_follow_up_at"]
        changed.append("next_follow_up_at")

    if not lead.email_normalized and not lead.phone:
        raise AppError("CONTACT_REQUIRED", "Keep an email or a phone number on the lead.", 422)
    if changed:
        activity_service.record(
            db,
            lead,
            activity_type="lead_updated",
            summary="Updated " + ", ".join(FIELD_LABELS.get(f, f) for f in changed),
            actor_membership_id=member.membership.id,
            details={"fields": changed},
        )
        event_service.emit(
            db, member.organization.id, "lead.updated", {"lead_id": str(lead.id), "fields": changed}
        )
    db.commit()
    db.refresh(lead)
    return lead


def set_archived(db: Session, member: MemberContext, lead_id: uuid.UUID, archived: bool) -> Lead:
    if member.scope("leads.archive") != "all":
        raise AppError("PERMISSION_DENIED", "You don't have permission to archive leads.", 403)
    lead = get_lead(db, member, lead_id)
    if archived == (lead.archived_at is not None):
        return lead
    lead.archived_at = utcnow() if archived else None
    activity_service.record(
        db,
        lead,
        activity_type="lead_archived" if archived else "lead_restored",
        summary=f"{'Archived' if archived else 'Restored'} by {member.user.full_name}",
        actor_membership_id=member.membership.id,
    )
    db.commit()
    db.refresh(lead)
    return lead


def delete_lead(
    db: Session, member: MemberContext, lead_id: uuid.UUID, ip_address: str | None
) -> None:
    """Permanently delete a lead and its inquiries, timeline and notes (Owner/Admin)."""
    if member.scope("leads.delete") != "all":
        raise AppError(
            "PERMISSION_DENIED", "Only Owners and Admins can permanently delete leads.", 403
        )
    lead = get_lead(db, member, lead_id)
    audit_service.record(
        db,
        organization_id=member.organization.id,
        actor_user_id=member.user.id,
        action="lead.deleted",
        entity_type="lead",
        entity_id=lead.id,
        details={"name": lead.full_name},
        ip_address=ip_address,
    )
    db.delete(lead)
    db.commit()


def bulk(db: Session, member: MemberContext, body: BulkAction) -> BulkResult:
    leads = list(
        db.scalars(visible(select(Lead), member).where(Lead.id.in_(body.lead_ids))).unique()
    )
    updated = 0
    if body.action == "assign":
        if member.scope("leads.assign") != "all":
            raise AppError("PERMISSION_DENIED", "You don't have permission to assign leads.", 403)
        owner_id = None if body.unassign else body.owner_membership_id
        if owner_id is None and not body.unassign:
            raise AppError(
                "VALIDATION_ERROR",
                "Choose who to assign to.",
                422,
                {"owner_membership_id": "Required"},
            )
        if owner_id is not None:
            _active_member(db, member, owner_id)
        for lead in leads:
            if lead.owner_membership_id != owner_id:
                previous = lead.owner_membership_id
                lead.owner_membership_id = owner_id
                _record_assignment(db, member, lead, owner_id, previous)
                updated += 1
    elif body.action == "change_stage":
        if body.stage_id is None:
            raise AppError("VALIDATION_ERROR", "Choose a stage.", 422, {"stage_id": "Required"})
        for lead in leads:
            if not _allowed(member, "pipeline.move_stage", lead) or lead.stage_id == body.stage_id:
                continue
            if lead.stage.is_terminal:  # bulk never reopens; do that one by one
                continue
            _change_stage(
                db,
                member,
                lead,
                body.stage_id,
                body.lost_reason,
                reopen=False,
                lost_details=body.lost_details,
            )
            updated += 1
    else:
        if member.scope("leads.archive") != "all":
            raise AppError("PERMISSION_DENIED", "You don't have permission to archive leads.", 403)
        archive = body.action == "archive"
        for lead in leads:
            if archive == (lead.archived_at is not None):
                continue
            lead.archived_at = utcnow() if archive else None
            activity_service.record(
                db,
                lead,
                activity_type="lead_archived" if archive else "lead_restored",
                summary=f"{'Archived' if archive else 'Restored'} by {member.user.full_name}",
                actor_membership_id=member.membership.id,
            )
            updated += 1
    db.commit()
    return BulkResult(updated=updated, skipped=len(body.lead_ids) - updated)


# ---------------------------------------------------------------- export


def _csv_safe(value: object) -> str:
    """Stop spreadsheet formula injection: a cell starting with = + - @ is
    treated as a formula by Excel, so it gets a leading apostrophe."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def export_csv(db: Session, member: MemberContext, filters: LeadFilters) -> Iterator[str]:
    query = (
        _apply_filters(select(Lead), member, filters)
        .order_by(Lead.created_at.desc())
        .limit(MAX_EXPORT_ROWS)
    )
    leads = list(db.scalars(query).unique())
    zone = ZoneInfo(member.organization.timezone)
    header = [
        "Name",
        "Email",
        "Phone",
        "Company",
        "Source",
        "Stage",
        "Priority",
        "AI score",
        "Assigned to",
        "Location",
        "Budget",
        "Deal value",
        "Created",
        "Last activity",
    ]
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    yield "\ufeff" + buffer.getvalue()  # BOM so Excel reads UTF-8 (Urdu names, typographic quotes)
    for lead in leads:
        buffer.seek(0)
        buffer.truncate()
        writer.writerow(
            [
                _csv_safe(v)
                for v in (
                    lead.full_name,
                    lead.email,
                    lead.phone,
                    lead.company_name,
                    SOURCE_LABELS.get(lead.source, lead.source),
                    lead.stage.name,
                    (lead.priority or "").title(),
                    lead.score,
                    lead.owner.user.full_name if lead.owner else "",
                    lead.location,
                    lead.budget_amount,
                    lead.deal_value,
                    lead.created_at.astimezone(zone).strftime("%Y-%m-%d %H:%M"),
                    lead.last_activity_summary,
                )
            ]
        )
        yield buffer.getvalue()


# ---------------------------------------------------------------- timeline, inquiries, notes


def activities(
    db: Session, member: MemberContext, lead_id: uuid.UUID, limit: int = 200
) -> list[ActivityOut]:
    lead = get_lead(db, member, lead_id)
    rows = db.scalars(
        select(Activity)
        .where(Activity.lead_id == lead.id)
        .order_by(Activity.created_at.desc())
        .limit(limit)
    ).unique()
    return [
        ActivityOut(
            id=a.id,
            type=a.type,
            summary=a.summary,
            actor_type=a.actor_type,
            actor_name=a.actor.user.full_name if a.actor else None,
            details=a.details,
            created_at=a.created_at,
        )
        for a in rows
    ]


def inquiries(db: Session, member: MemberContext, lead_id: uuid.UUID) -> list[InquiryOut]:
    lead = get_lead(db, member, lead_id)
    rows = db.scalars(
        select(Inquiry).where(Inquiry.lead_id == lead.id).order_by(Inquiry.created_at.desc())
    )
    return [InquiryOut.model_validate(i, from_attributes=True) for i in rows]


def _note_out(member: MemberContext, note: Note) -> NoteOut:
    return NoteOut(
        id=note.id,
        body=note.body,
        author_name=note.author.user.full_name if note.author else None,
        author_membership_id=note.author_membership_id,
        created_at=note.created_at,
        updated_at=note.updated_at,
        can_edit=note.author_membership_id == member.membership.id,
    )


def notes(db: Session, member: MemberContext, lead_id: uuid.UUID) -> list[NoteOut]:
    lead = get_lead(db, member, lead_id)
    rows = db.scalars(
        select(Note).where(Note.lead_id == lead.id).order_by(Note.created_at.desc())
    ).unique()
    return [_note_out(member, n) for n in rows]


def add_note(db: Session, member: MemberContext, lead_id: uuid.UUID, body: str) -> NoteOut:
    lead = get_lead(db, member, lead_id)  # anyone who can see the lead can add a note
    note = Note(
        organization_id=lead.organization_id,
        lead_id=lead.id,
        author_membership_id=member.membership.id,
        body=body,
    )
    db.add(note)
    activity_service.record(
        db,
        lead,
        activity_type="note_added",
        summary=f"Note added by {member.user.full_name}",
        actor_membership_id=member.membership.id,
        details={"excerpt": body[:120]},
    )
    db.commit()
    db.refresh(note)
    return _note_out(member, note)


def _own_note(db: Session, member: MemberContext, lead_id: uuid.UUID, note_id: uuid.UUID) -> Note:
    lead = get_lead(db, member, lead_id)
    note = db.scalar(select(Note).where(Note.id == note_id, Note.lead_id == lead.id))
    if note is None:
        raise AppError("NOTE_NOT_FOUND", "Note not found.", 404)
    return note


def edit_note(
    db: Session, member: MemberContext, lead_id: uuid.UUID, note_id: uuid.UUID, body: str
) -> NoteOut:
    note = _own_note(db, member, lead_id, note_id)
    if note.author_membership_id != member.membership.id:
        raise AppError("PERMISSION_DENIED", "You can only edit your own notes.", 403)
    note.body = body
    db.commit()
    db.refresh(note)
    return _note_out(member, note)


def delete_note(db: Session, member: MemberContext, lead_id: uuid.UUID, note_id: uuid.UUID) -> None:
    note = _own_note(db, member, lead_id, note_id)
    is_author = note.author_membership_id == member.membership.id
    if not is_author and member.scope("leads.edit") != "all":
        raise AppError("PERMISSION_DENIED", "You can only delete your own notes.", 403)
    db.delete(note)
    db.commit()


def pipelines(db: Session, member: MemberContext) -> list[PipelineOut]:
    rows = db.scalars(
        select(Pipeline)
        .where(Pipeline.organization_id == member.organization.id)
        .order_by(Pipeline.position)
    )
    return [
        PipelineOut(id=p.id, name=p.name, stages=[_stage_out(s) for s in p.stages]) for p in rows
    ]
