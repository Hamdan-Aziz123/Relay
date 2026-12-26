"""Turning an inquiry into a lead without creating duplicates.

Policy (implementation plan, Part 6.7):

1. Normalize: email → trimmed lowercase; phone → E.164 (+923001234567).
2. Look only inside the same organization. Archived leads count (and are
   brought back automatically).
3. Match order: exact email → exact phone → no match.
4. Match → attach the new inquiry to that lead, fill only *empty* fields,
   never overwrite existing ones (differences are noted in the timeline).
5. Email matches lead A but phone matches lead B → attach to A and flag
   "possible duplicate of B" for a manager to review.
6. No match → create a new lead in the first stage of the default pipeline.
7. Always: store the inquiry exactly as received, add a timeline entry and an
   outbox event, all in one transaction.

Race conditions: two submissions from the same person can arrive at the same
moment (double click, two tabs). Both would look, find nothing, and both create
a lead. Two guards stop that:

- A PostgreSQL *advisory lock* on "this organization + this email/phone":
  the second request waits until the first has committed, then finds its lead.
- The unique index (organization_id, email_normalized) as a final safety net:
  if a duplicate insert slips through anyway it fails, and we attach instead.

Idempotency: the public form sends a `submission_id` once per form fill. If
the same submission arrives again, the original reference is returned and
nothing new is stored.
"""

import hashlib
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Inquiry, Lead, Organization, Pipeline, PipelineStage, PublicForm
from app.schemas.leads import SOURCE_LABELS
from app.services import activity_service, counter_service, event_service
from app.services.normalization import (
    normalize_email,
    normalize_phone,
    parse_budget,
    reference_prefix,
)

MatchedBy = Literal["email", "phone", "none"]

# Fields copied from an inquiry onto the lead when the lead's value is empty.
_FILLABLE = ("phone", "company_name", "location", "interest", "budget_text", "timeline_text")


@dataclass
class InquiryInput:
    first_name: str
    last_name: str | None
    email: str | None
    phone: str | None
    source: str
    company_name: str | None = None
    interest: str | None = None
    budget_text: str | None = None
    location: str | None = None
    timeline_text: str | None = None
    message: str | None = None
    consent: bool = False
    submission_id: uuid.UUID | None = None
    raw_payload: dict[str, Any] = field(default_factory=dict)
    ip_address: str | None = None
    user_agent: str | None = None
    # Set for leads added by a team member (Add lead drawer).
    created_by_membership_id: uuid.UUID | None = None
    owner_membership_id: uuid.UUID | None = None
    stage_id: uuid.UUID | None = None
    requirements: str | None = None
    # Added to the lead.created / inquiry.received events (CSV import: Phase 10).
    event_extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class CaptureResult:
    lead: Lead
    inquiry: Inquiry
    created: bool
    matched_by: MatchedBy
    replayed: bool = False  # same submission_id seen before: nothing new stored
    conflict_with: Lead | None = None


def hash_ip(ip_address: str | None) -> str | None:
    """Store a hash, not the visitor's IP (enough to spot abuse, less personal data)."""
    if not ip_address:
        return None
    return hashlib.sha256(f"relay-inquiry:{ip_address}".encode()).hexdigest()[:32]


def _lock(db: Session, key: str) -> None:
    db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(key, 0))))


def default_pipeline(db: Session, organization_id: uuid.UUID) -> Pipeline:
    pipeline = db.scalar(
        select(Pipeline).where(Pipeline.organization_id == organization_id, Pipeline.is_default)
    )
    if pipeline is None or not pipeline.stages:
        raise RuntimeError("Organization has no default pipeline. Run the database migrations.")
    return pipeline


def find_matches(
    db: Session, organization_id: uuid.UUID, email_n: str | None, phone_n: str | None
) -> tuple[Lead | None, Lead | None]:
    by_email = (
        db.scalar(
            select(Lead).where(
                Lead.organization_id == organization_id, Lead.email_normalized == email_n
            )
        )
        if email_n
        else None
    )
    by_phone = (
        db.scalar(
            select(Lead)
            .where(Lead.organization_id == organization_id, Lead.phone_e164 == phone_n)
            .order_by(Lead.created_at)
            .limit(1)
        )
        if phone_n
        else None
    )
    return by_email, by_phone


def _reference_code(db: Session, organization: Organization) -> str:
    form = db.scalar(select(PublicForm).where(PublicForm.organization_id == organization.id))
    prefix = form.reference_prefix if form else reference_prefix(organization.name)
    year = datetime.now(ZoneInfo(organization.timezone)).year
    number = counter_service.next_value(db, organization.id, f"inquiry:{year}")
    # Start at 1001 so references look like SR-2026-1001, not SR-2026-1.
    return f"{prefix}-{year}-{1000 + number}"


def _excerpt(text: str | None, limit: int = 90) -> str | None:
    if not text:
        return None
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def capture(db: Session, organization: Organization, data: InquiryInput) -> CaptureResult:
    """Store an inquiry and attach it to an existing lead or a new one.

    Runs inside the caller's transaction; the caller commits.
    """
    email_n = normalize_email(data.email)
    phone_n = normalize_phone(data.phone, organization.default_phone_region)
    if not email_n and not (data.phone and data.phone.strip()):
        raise AppError(
            "CONTACT_REQUIRED",
            "Add an email or a phone number so the team can reply.",
            422,
            {"email": "Email or phone is required."},
        )

    # Serialize submissions for the same person (sorted: no deadlocks).
    keys = sorted(
        {
            f"{organization.id}:email:{email_n}" if email_n else "",
            f"{organization.id}:phone:{phone_n}" if phone_n else "",
        }
        - {""}
    )
    for key in keys:
        _lock(db, key)
    if data.submission_id is not None:
        _lock(db, f"{organization.id}:submission:{data.submission_id}")
        previous = db.scalar(
            select(Inquiry).where(
                Inquiry.organization_id == organization.id,
                Inquiry.submission_id == data.submission_id,
            )
        )
        if previous is not None:
            lead = db.get(Lead, previous.lead_id)
            assert lead is not None  # noqa: S101 - FK guarantees it
            return CaptureResult(
                lead=lead,
                inquiry=previous,
                created=False,
                matched_by=previous.matched_by,  # type: ignore[arg-type]
                replayed=True,
            )

    by_email, by_phone = find_matches(db, organization.id, email_n, phone_n)
    lead = by_email or by_phone
    matched_by: MatchedBy = "email" if by_email else "phone" if by_phone else "none"
    conflict_with = by_phone if by_email and by_phone and by_email.id != by_phone.id else None
    created = False

    if lead is None:
        lead, created = _create_lead(db, organization, data, email_n, phone_n)
        if not created:  # lost a race on the unique email index: attach instead
            matched_by = "email"

    now = datetime.now(UTC)
    inquiry = Inquiry(
        organization_id=organization.id,
        lead_id=lead.id,
        reference_code=_reference_code(db, organization),
        source=data.source,
        submission_id=data.submission_id,
        full_name=" ".join(p for p in (data.first_name, data.last_name) if p),
        email=data.email,
        phone=data.phone,
        company_name=data.company_name,
        interest=data.interest,
        budget_text=data.budget_text,
        location=data.location,
        timeline_text=data.timeline_text,
        message=data.message,
        consent=data.consent,
        matched_by=matched_by,
        raw_payload=data.raw_payload,
        ip_hash=hash_ip(data.ip_address),
        user_agent=(data.user_agent or "")[:300] or None,
        created_by_membership_id=data.created_by_membership_id,
        created_at=now,
    )
    db.add(inquiry)
    db.flush()

    source_label = SOURCE_LABELS.get(data.source, data.source)
    actor_type: activity_service.ActorType = "user" if data.created_by_membership_id else "customer"
    if created:
        activity_service.record(
            db,
            lead,
            activity_type="lead_created",
            summary=f"Lead created from {source_label} inquiry",
            actor_type=actor_type,
            actor_membership_id=data.created_by_membership_id,
            details={
                "inquiry_id": str(inquiry.id),
                "reference": inquiry.reference_code,
                "excerpt": _excerpt(data.message),
            },
        )
        event_service.emit(
            db,
            organization.id,
            "lead.created",
            {
                "lead_id": str(lead.id),
                "inquiry_id": str(inquiry.id),
                "source": data.source,
                **data.event_extra,
            },
        )
    else:
        changes = _fill_empty_fields(lead, data, phone_n)
        if lead.archived_at is not None:
            lead.archived_at = None
            activity_service.record(
                db,
                lead,
                activity_type="lead_restored",
                summary="Lead restored from archive by a new inquiry",
                actor_type="system",
            )
        activity_service.record(
            db,
            lead,
            activity_type="inquiry_attached",
            summary=(
                f"New inquiry attached to this lead · matched by {matched_by}, no duplicate created"
            ),
            actor_type=actor_type,
            actor_membership_id=data.created_by_membership_id,
            details={
                "inquiry_id": str(inquiry.id),
                "reference": inquiry.reference_code,
                "matched_by": matched_by,
                "filled_fields": changes["filled"],
                "different_values": changes["different"],
                "excerpt": _excerpt(data.message),
            },
        )
        if lead.owner_membership_id and lead.owner_membership_id != data.created_by_membership_id:
            event_service.notify(
                db,
                organization_id=organization.id,
                recipient_membership_id=lead.owner_membership_id,
                notification_type="lead.inquiry_received",
                title=f"New inquiry from {lead.full_name}",
                body=_excerpt(data.message),
                link=f"/leads/{lead.id}",
            )

    if conflict_with is not None:
        lead.possible_duplicate_of_id = conflict_with.id
        activity_service.record(
            db,
            lead,
            activity_type="possible_duplicate",
            summary=(
                f"Possible duplicate: the phone number also belongs to {conflict_with.full_name}"
            ),
            actor_type="system",
            details={"other_lead_id": str(conflict_with.id)},
        )
        event_service.notify_permission_holders(
            db,
            organization_id=organization.id,
            permission="leads.edit",
            notification_type="lead.possible_duplicate",
            title="Possible duplicate lead",
            body=f"{lead.full_name} and {conflict_with.full_name} share a phone number.",
            link=f"/leads/{lead.id}",
        )

    # The message also goes to the inbox (imported here: inbox_service imports
    # lead_service, which imports this module).
    from app.services import inbox_service

    db.flush()
    inbox_service.record_inquiry(db, lead, inquiry)

    event_service.emit(
        db,
        organization.id,
        "inquiry.received",
        {
            "lead_id": str(lead.id),
            "inquiry_id": str(inquiry.id),
            "matched_by": matched_by,
            **data.event_extra,
        },
    )
    db.flush()
    return CaptureResult(
        lead=lead,
        inquiry=inquiry,
        created=created,
        matched_by=matched_by,
        conflict_with=conflict_with,
    )


def _create_lead(
    db: Session,
    organization: Organization,
    data: InquiryInput,
    email_n: str | None,
    phone_n: str | None,
) -> tuple[Lead, bool]:
    pipeline = default_pipeline(db, organization.id)
    stage: PipelineStage = pipeline.stages[0]
    if data.stage_id is not None:
        # Any open stage of any of the organization's pipelines (Phase 4).
        chosen = db.scalar(
            select(PipelineStage).where(
                PipelineStage.id == data.stage_id,
                PipelineStage.organization_id == organization.id,
                PipelineStage.kind == "open",
            )
        )
        if chosen is None:
            raise AppError(
                "STAGE_NOT_FOUND",
                "Choose an open stage of one of your pipelines.",
                422,
                {"stage_id": "Unknown stage"},
            )
        stage = chosen
    budget_amount: Decimal | None = parse_budget(data.budget_text)
    lead = Lead(
        organization_id=organization.id,
        pipeline_id=stage.pipeline_id,
        stage_id=stage.id,
        owner_membership_id=data.owner_membership_id,
        created_by_membership_id=data.created_by_membership_id,
        first_name=data.first_name,
        last_name=data.last_name,
        email=data.email.strip() if data.email else None,
        email_normalized=email_n,
        phone=data.phone,
        phone_e164=phone_n,
        company_name=data.company_name,
        source=data.source,
        location=data.location,
        interest=data.interest,
        budget_amount=budget_amount,
        budget_currency=organization.currency,
        budget_text=data.budget_text,
        timeline_text=data.timeline_text,
        requirements=data.requirements or data.message,
        deal_value=budget_amount,  # decision D12: defaults to the budget, editable
        position=-time.time(),  # newest at the top of its pipeline column
        qualification_status="pending" if data.source == "website_form" else "not_started",
    )
    savepoint = db.begin_nested()
    try:
        db.add(lead)
        db.flush()
    except IntegrityError:
        savepoint.rollback()
        existing = db.scalar(
            select(Lead).where(
                Lead.organization_id == organization.id, Lead.email_normalized == email_n
            )
        )
        if existing is None:
            raise
        return existing, False
    savepoint.commit()
    db.refresh(lead)  # loads the computed full_name and the stage
    return lead, True


def _fill_empty_fields(lead: Lead, data: InquiryInput, phone_n: str | None) -> dict[str, list[str]]:
    """Fill the lead's empty fields from the inquiry; never overwrite."""
    filled: list[str] = []
    different: list[str] = []
    incoming: dict[str, str | None] = {
        "phone": data.phone,
        "company_name": data.company_name,
        "location": data.location,
        "interest": data.interest,
        "budget_text": data.budget_text,
        "timeline_text": data.timeline_text,
    }
    for name in _FILLABLE:
        value = incoming[name]
        if not value:
            continue
        current = getattr(lead, name)
        if current in (None, ""):
            setattr(lead, name, value)
            filled.append(name)
            if name == "phone" and lead.phone_e164 is None:
                lead.phone_e164 = phone_n
            if name == "budget_text" and lead.budget_amount is None:
                lead.budget_amount = parse_budget(value)
                if lead.deal_value is None:
                    lead.deal_value = lead.budget_amount
        elif str(current).strip().lower() != value.strip().lower():
            different.append(name)
    if not lead.email_normalized and data.email:
        lead.email = data.email.strip()
        lead.email_normalized = normalize_email(data.email)
        filled.append("email")
    return {"filled": filled, "different": different}
