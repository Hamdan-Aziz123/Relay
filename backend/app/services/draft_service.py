"""Email drafts: generate → edit → submit → approve → send (human in the loop).

The rules live here, on the server, so no button or API call can skip them:

- Only people who may reply to the lead (`drafts.generate`, own leads for agents)
  can generate, edit or submit drafts.
- When the organization requires approval (the default), a draft can only be
  sent after someone with `drafts.approve` approves *this version* of it.
  Sales Agents may approve their own drafts only if AI Agent → Approval Settings
  allows it.
- Sending creates one `outbound_emails` row with a unique idempotency key. The
  worker checks the approval again right before sending, sends once, and never
  re-sends an email whose outcome is unknown.
"""

import logging
import smtplib
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.context import MemberContext
from app.core.database import SessionLocal, run_after_commit
from app.core.errors import AppError
from app.core.tenancy import system_context, use_organization
from app.integrations.email.base import EmailSender, get_sender
from app.integrations.email.message import EmailMessage
from app.models import (
    AIAgentConfig,
    AITask,
    Approval,
    Conversation,
    EmailDraft,
    Lead,
    Message,
    Organization,
    OrganizationMembership,
    OutboundEmail,
)
from app.schemas.inbox import ApprovalOut, DraftOut, DraftPermissions, DraftUpdate
from app.services import activity_service, ai_config_service, event_service, inbox_service
from app.services.lead_service import _member_ref
from app.workers import queue

logger = logging.getLogger(__name__)

ACTIVE = ("generating", "draft", "submitted", "approved", "sending")
MAX_SEND_ATTEMPTS = 3
UNKNOWN_OUTCOME = (
    "Delivery status unknown: the worker stopped while sending. Check Mailpit before retrying."
)


def _now() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------- permissions


def _config(db: Session, organization: Organization) -> AIAgentConfig:
    return ai_config_service.get_or_create(db, organization)


def _can_reply(member: MemberContext, lead: Lead) -> bool:
    scope = member.scope("drafts.generate")
    return scope == "all" or (
        scope == "assigned" and lead.owner_membership_id == member.membership.id
    )


def _can_approve(member: MemberContext, draft: EmailDraft | None, config: AIAgentConfig) -> bool:
    if member.scope("drafts.approve") == "all":
        return True
    return bool(
        config.agents_can_self_approve
        and draft is not None
        and draft.created_by_membership_id == member.membership.id
    )


def permissions(db: Session, member: MemberContext, conversation: Conversation) -> DraftPermissions:
    config = _config(db, member.organization)
    draft = _active(db, conversation.id)
    return DraftPermissions(
        can_reply=_can_reply(member, conversation.lead),
        can_approve=_can_approve(member, draft, config),
        approval_required=config.require_email_approval,
    )


# ---------------------------------------------------------------- reading


def _active(db: Session, conversation_id: uuid.UUID) -> EmailDraft | None:
    return db.scalar(
        select(EmailDraft).where(
            EmailDraft.conversation_id == conversation_id, EmailDraft.status.in_(ACTIVE)
        )
    )


def draft_out(db: Session, draft: EmailDraft) -> DraftOut:
    approvals = list(
        db.scalars(
            select(Approval).where(Approval.draft_id == draft.id).order_by(Approval.decided_at)
        )
    )
    ids = {a.decided_by_membership_id for a in approvals if a.decided_by_membership_id}
    if draft.created_by_membership_id:
        ids.add(draft.created_by_membership_id)
    members = (
        {
            m.id: m
            for m in db.scalars(
                select(OrganizationMembership).where(OrganizationMembership.id.in_(ids))
            )
        }
        if ids
        else {}
    )
    return DraftOut(
        id=draft.id,
        source=draft.source,  # type: ignore[arg-type]
        status=draft.status,  # type: ignore[arg-type]
        version=draft.version,
        subject=draft.subject,
        body=draft.body,
        instructions=draft.instructions,
        assumptions=list(draft.assumptions),
        needs_info=list(draft.needs_info),
        edited=draft.edited,
        error_message=draft.error_message,
        created_by=_member_ref(members.get(draft.created_by_membership_id))
        if draft.created_by_membership_id
        else None,
        submitted_at=draft.submitted_at,
        approvals=[
            ApprovalOut(
                decision=a.decision,
                decided_by=_member_ref(members.get(a.decided_by_membership_id))
                if a.decided_by_membership_id
                else None,
                comment=a.comment,
                draft_version=a.draft_version,
                decided_at=a.decided_at,
            )
            for a in approvals
        ],
        created_at=draft.created_at,
        updated_at=draft.updated_at,
    )


def active_draft_out(db: Session, conversation: Conversation) -> DraftOut | None:
    draft = _active(db, conversation.id)
    if draft is None:
        # Show the latest failed/rejected one too, so the user sees what happened.
        draft = db.scalar(
            select(EmailDraft)
            .where(
                EmailDraft.conversation_id == conversation.id,
                EmailDraft.status.in_(("failed", "rejected")),
            )
            .order_by(EmailDraft.updated_at.desc())
            .limit(1)
        )
    return draft_out(db, draft) if draft else None


def get_draft(db: Session, member: MemberContext, draft_id: uuid.UUID) -> EmailDraft:
    draft = db.scalar(
        select(EmailDraft).where(
            EmailDraft.id == draft_id, EmailDraft.organization_id == member.organization.id
        )
    )
    if draft is None:
        raise AppError("DRAFT_NOT_FOUND", "Draft not found.", 404)
    inbox_service.get_conversation(db, member, draft.conversation_id)  # visibility check
    return draft


def _require_reply(member: MemberContext, lead: Lead) -> None:
    if not _can_reply(member, lead):
        raise AppError("PERMISSION_DENIED", "You can't reply to this lead.", 403)


def _require_status(draft: EmailDraft, *allowed: str) -> None:
    if draft.status not in allowed:
        raise AppError(
            "INVALID_DRAFT_STATE",
            f"This draft is {draft.status.replace('_', ' ')}; that action isn't possible now.",
            409,
        )


# ---------------------------------------------------------------- creating drafts


def _queue_ai_task(db: Session, draft: EmailDraft, trigger: str, member: MemberContext) -> None:
    task = AITask(
        organization_id=draft.organization_id,
        type="draft",
        entity_type="email_draft",
        entity_id=draft.id,
        status="queued",
        trigger=trigger,
        requested_by_membership_id=member.membership.id,
        queued_at=_now(),
    )
    db.add(task)
    db.flush()
    draft.ai_task_id = task.id
    task_id = str(task.id)
    run_after_commit(db, lambda: queue.enqueue_ai("ai.generate_draft", task_id))


def _new_draft(
    db: Session, member: MemberContext, conversation: Conversation, **fields: object
) -> EmailDraft:
    lead = conversation.lead
    _require_reply(member, lead)
    if not lead.email:
        raise AppError("NO_EMAIL", "This lead has no email address to reply to.", 422)
    existing = _active(db, conversation.id)
    if existing is not None:
        raise AppError(
            "DRAFT_IN_PROGRESS",
            "There's already a draft for this conversation. Finish or withdraw it first.",
            409,
        )
    draft = EmailDraft(
        organization_id=conversation.organization_id,
        conversation_id=conversation.id,
        lead_id=lead.id,
        created_by_membership_id=member.membership.id,
        **fields,
    )
    db.add(draft)
    try:
        db.flush()
    except IntegrityError as exc:  # two clicks at once: the unique index wins
        db.rollback()
        raise AppError(
            "DRAFT_IN_PROGRESS", "A draft was just started for this conversation.", 409
        ) from exc
    return draft


def generate(
    db: Session, member: MemberContext, conversation_id: uuid.UUID, instructions: str | None
) -> EmailDraft:
    conversation = inbox_service.get_conversation(db, member, conversation_id)
    draft = _new_draft(
        db, member, conversation, source="ai", status="generating", instructions=instructions
    )
    _queue_ai_task(db, draft, "generate", member)
    db.commit()
    return draft


def create_manual(
    db: Session, member: MemberContext, conversation_id: uuid.UUID, subject: str, body: str
) -> EmailDraft:
    conversation = inbox_service.get_conversation(db, member, conversation_id)
    draft = _new_draft(
        db, member, conversation, source="manual", status="draft", subject=subject, body=body
    )
    db.commit()
    return draft


def refine(
    db: Session,
    member: MemberContext,
    draft_id: uuid.UUID,
    action: str,
    instructions: str | None,
) -> EmailDraft:
    draft = get_draft(db, member, draft_id)
    _require_reply(member, db.get(Lead, draft.lead_id))  # type: ignore[arg-type]
    _require_status(draft, "draft", "failed", "rejected")
    # Reusing a failed/rejected row makes it active again: only one may be active.
    if draft.status in ("failed", "rejected") and _active(db, draft.conversation_id) is not None:
        raise AppError("DRAFT_IN_PROGRESS", "Another draft is already in progress.", 409)
    draft.status = "generating"
    draft.version += 1
    draft.error_message = None
    draft.instructions = instructions or draft.instructions
    draft.source = "ai"
    _queue_ai_task(db, draft, f"refine:{action}", member)
    db.commit()
    return draft


def edit(db: Session, member: MemberContext, draft_id: uuid.UUID, body: DraftUpdate) -> EmailDraft:
    draft = get_draft(db, member, draft_id)
    _require_reply(member, db.get(Lead, draft.lead_id))  # type: ignore[arg-type]
    _require_status(draft, "draft", "rejected")
    if body.version != draft.version:
        raise AppError(
            "VERSION_CONFLICT", "This draft changed since you opened it. Reload to continue.", 409
        )
    if body.subject is not None:
        draft.subject = body.subject
    if body.body is not None:
        draft.body = body.body
    draft.version += 1
    draft.edited = True
    draft.status = "draft"  # an edited rejected draft is a new draft
    db.commit()
    return draft


# ---------------------------------------------------------------- approval


def submit(db: Session, member: MemberContext, draft_id: uuid.UUID) -> EmailDraft:
    draft = get_draft(db, member, draft_id)
    lead = db.get(Lead, draft.lead_id)
    assert lead is not None  # noqa: S101 - draft has a lead (FK)
    _require_reply(member, lead)
    _require_status(draft, "draft")
    if not draft.subject.strip() or not draft.body.strip():
        raise AppError("DRAFT_EMPTY", "Add a subject and a message before submitting.", 422)
    draft.status = "submitted"
    draft.submitted_at = _now()
    activity_service.record(
        db,
        lead,
        activity_type="draft_submitted",
        summary=f"Email draft submitted for approval: {draft.subject}"[:300],
        actor_membership_id=member.membership.id,
        details={"draft_id": str(draft.id), "version": draft.version},
    )
    event_service.emit(db, draft.organization_id, "draft.submitted", {"draft_id": str(draft.id)})
    event_service.notify_permission_holders(
        db,
        organization_id=draft.organization_id,
        permission="drafts.approve",
        notification_type="draft.submitted",
        title=f"Email to {lead.full_name} is waiting for approval",
        body=draft.subject,
        link=f"/inbox/{draft.conversation_id}",
        exclude_membership_id=member.membership.id,
    )
    db.commit()
    return draft


def approve(
    db: Session, member: MemberContext, draft_id: uuid.UUID, comment: str | None
) -> EmailDraft:
    draft = get_draft(db, member, draft_id)
    config = _config(db, member.organization)
    if not _can_approve(member, draft, config):
        raise AppError(
            "PERMISSION_DENIED", "Only Sales Managers and above can approve emails.", 403
        )
    _require_status(draft, "submitted")
    db.add(
        Approval(
            organization_id=draft.organization_id,
            draft_id=draft.id,
            draft_version=draft.version,
            requested_by_membership_id=draft.created_by_membership_id,
            decided_by_membership_id=member.membership.id,
            decision="approved",
            comment=comment,
            decided_at=_now(),
        )
    )
    draft.status = "approved"
    event_service.emit(db, draft.organization_id, "draft.approved", {"draft_id": str(draft.id)})
    _start_send(db, draft)
    db.commit()
    return draft


def reject(db: Session, member: MemberContext, draft_id: uuid.UUID, comment: str) -> EmailDraft:
    draft = get_draft(db, member, draft_id)
    config = _config(db, member.organization)
    if not _can_approve(member, draft, config):
        raise AppError("PERMISSION_DENIED", "Only Sales Managers and above can reject emails.", 403)
    _require_status(draft, "submitted")
    db.add(
        Approval(
            organization_id=draft.organization_id,
            draft_id=draft.id,
            draft_version=draft.version,
            requested_by_membership_id=draft.created_by_membership_id,
            decided_by_membership_id=member.membership.id,
            decision="rejected",
            comment=comment,
            decided_at=_now(),
        )
    )
    draft.status = "rejected"
    event_service.emit(db, draft.organization_id, "draft.rejected", {"draft_id": str(draft.id)})
    if draft.created_by_membership_id and draft.created_by_membership_id != member.membership.id:
        event_service.notify(
            db,
            organization_id=draft.organization_id,
            recipient_membership_id=draft.created_by_membership_id,
            notification_type="draft.rejected",
            title="Your email draft was sent back",
            body=comment,
            link=f"/inbox/{draft.conversation_id}",
        )
    db.commit()
    return draft


def withdraw(db: Session, member: MemberContext, draft_id: uuid.UUID) -> EmailDraft:
    draft = get_draft(db, member, draft_id)
    config = _config(db, member.organization)
    lead = db.get(Lead, draft.lead_id)
    if not ((lead is not None and _can_reply(member, lead)) or _can_approve(member, draft, config)):
        raise AppError("PERMISSION_DENIED", "You don't have permission to do this.", 403)
    _require_status(draft, "generating", "draft", "submitted", "rejected", "failed")
    draft.status = "withdrawn"  # a running AI job sees this and discards its answer
    db.commit()
    return draft


def send_without_approval(db: Session, member: MemberContext, draft_id: uuid.UUID) -> EmailDraft:
    """Only when the organization turned approval off (AI Agent → Approval Settings)."""
    draft = get_draft(db, member, draft_id)
    config = _config(db, member.organization)
    if config.require_email_approval:
        raise AppError(
            "APPROVAL_REQUIRED",
            "This email needs approval before it can be sent. Submit it for approval.",
            409,
        )
    _require_reply(member, db.get(Lead, draft.lead_id))  # type: ignore[arg-type]
    _require_status(draft, "draft")
    if not draft.subject.strip() or not draft.body.strip():
        raise AppError("DRAFT_EMPTY", "Add a subject and a message before sending.", 422)
    db.add(
        Approval(
            organization_id=draft.organization_id,
            draft_id=draft.id,
            draft_version=draft.version,
            requested_by_membership_id=member.membership.id,
            decided_by_membership_id=member.membership.id,
            decision="not_required",
            comment="Approval turned off in AI Agent settings",
            decided_at=_now(),
        )
    )
    draft.status = "approved"
    _start_send(db, draft)
    db.commit()
    return draft


def retry_send(db: Session, member: MemberContext, draft_id: uuid.UUID) -> EmailDraft:
    draft = get_draft(db, member, draft_id)
    config = _config(db, member.organization)
    lead = db.get(Lead, draft.lead_id)
    if not ((lead is not None and _can_reply(member, lead)) or _can_approve(member, draft, config)):
        raise AppError("PERMISSION_DENIED", "You don't have permission to do this.", 403)
    _require_status(draft, "failed")
    outbound = db.scalar(select(OutboundEmail).where(OutboundEmail.draft_id == draft.id))
    if outbound is None or not _has_approval(db, draft):
        raise AppError("INVALID_DRAFT_STATE", "This draft was never approved for sending.", 409)
    if outbound.status == "sent":
        raise AppError("ALREADY_SENT", "This email was already sent.", 409)
    outbound.status = "queued"
    outbound.attempts = 0
    draft.status = "sending"
    draft.error_message = None
    outbound_id = str(outbound.id)
    run_after_commit(db, lambda: queue.enqueue_outbound(outbound_id))
    db.commit()
    return draft


# ---------------------------------------------------------------- sending


def _has_approval(db: Session, draft: EmailDraft) -> bool:
    return (
        db.scalar(
            select(Approval.id).where(
                Approval.draft_id == draft.id,
                Approval.draft_version == draft.version,
                Approval.decision.in_(("approved", "not_required")),
            )
        )
        is not None
    )


def _start_send(db: Session, draft: EmailDraft) -> None:
    lead = db.get(Lead, draft.lead_id)
    if lead is None or not lead.email:
        raise AppError("NO_EMAIL", "This lead has no email address.", 422)
    draft.status = "sending"
    outbound = OutboundEmail(
        organization_id=draft.organization_id,
        draft_id=draft.id,
        # One email per draft version, ever: a retried job finds this row.
        idempotency_key=f"draft:{draft.id}:v{draft.version}",
        message_id=f"<relay-{draft.id}-v{draft.version}@relay.local>",
        to_address=lead.email,
        status="queued",
        provider="smtp",
    )
    db.add(outbound)
    db.flush()
    outbound_id = str(outbound.id)
    run_after_commit(db, lambda: queue.enqueue_outbound(outbound_id))


def simulate_outage(organization: Organization) -> bool:
    """Development-only switch used to practise the failure → retry demo (Phase 8)."""
    return get_settings().app_env != "production" and bool(
        (organization.dev_flags or {}).get("simulate_email_outage")
    )


def deliver_outbound(outbound_id: object, sender: EmailSender | None = None) -> str:
    """Worker job: send one approved email exactly once. Returns the new status or "retry"."""
    outbound_uuid = uuid.UUID(str(outbound_id))
    with SessionLocal() as db:
        with system_context(db):
            outbound = db.get(OutboundEmail, outbound_uuid)
        if outbound is None:
            return "missing"
        if outbound.status == "sent":
            return "sent"  # idempotent: already done
        use_organization(db, outbound.organization_id)
        draft = db.get(EmailDraft, outbound.draft_id)
        if draft is None:
            return "missing"
        if outbound.status == "sending":
            # A previous attempt may have sent it before crashing. Never resend blindly.
            outbound.status = "failed"
            outbound.last_error = UNKNOWN_OUTCOME
            draft.status = "failed"
            draft.error_message = UNKNOWN_OUTCOME
            db.commit()
            return "failed"
        if outbound.status != "queued" or draft.status != "sending" or not _has_approval(db, draft):
            outbound.status = "failed"
            outbound.last_error = "No approval for this version of the draft."
            draft.status = "failed"
            draft.error_message = outbound.last_error
            db.commit()
            logger.warning("Refused to send outbound email %s without approval", outbound.id)
            return "failed"

        conversation = db.get(Conversation, draft.conversation_id)
        lead = db.get(Lead, draft.lead_id)
        organization = db.get(Organization, draft.organization_id)
        assert conversation is not None and lead is not None and organization is not None  # noqa: S101
        last_inbound = db.scalar(
            select(Message.email_message_id)
            .where(
                Message.conversation_id == conversation.id,
                Message.direction == "inbound",
                Message.email_message_id.is_not(None),
            )
            .order_by(Message.created_at.desc())
            .limit(1)
        )
        outbound.status = "sending"
        outbound.attempts += 1
        db.commit()  # record the attempt BEFORE talking to SMTP

        address = get_settings().email_from.split("<")[-1].rstrip(">").strip()
        headers = {
            "Message-ID": outbound.message_id,
            "From": f"{organization.name} <{address}>",
        }
        if last_inbound:
            headers["In-Reply-To"] = last_inbound
            headers["References"] = last_inbound
        message = EmailMessage(
            to=outbound.to_address,
            subject=draft.subject,
            text=draft.body,
            kind="customer_reply",
            headers=headers,
        )
        try:
            if simulate_outage(organization):
                raise TimeoutError("Simulated email outage (Settings → Integrations)")
            (sender or get_sender()).send(message)
        except (smtplib.SMTPException, OSError) as exc:
            outbound.last_error = f"{exc.__class__.__name__}: could not reach the mail server"
            if outbound.attempts < MAX_SEND_ATTEMPTS:
                outbound.status = "queued"
                db.commit()
                return "retry"
            outbound.status = "failed"
            draft.status = "failed"
            draft.error_message = "Sending failed after 3 attempts. Check Mailpit, then retry."
            event_service.emit(
                db, draft.organization_id, "email.failed", {"draft_id": str(draft.id)}
            )
            if draft.created_by_membership_id:
                event_service.notify(
                    db,
                    organization_id=draft.organization_id,
                    recipient_membership_id=draft.created_by_membership_id,
                    notification_type="email.failed",
                    title=f"Email to {lead.full_name} could not be sent",
                    link=f"/inbox/{conversation.id}",
                )
            db.commit()
            return "failed"

        now = _now()
        outbound.status = "sent"
        outbound.sent_at = now
        outbound.last_error = None
        sent = Message(
            organization_id=draft.organization_id,
            conversation_id=conversation.id,
            direction="outbound",
            author_membership_id=draft.created_by_membership_id,
            from_address=address,
            to_address=outbound.to_address,
            subject=draft.subject,
            body_text=draft.body,
            email_message_id=outbound.message_id,
            in_reply_to=last_inbound,
            delivery_status="sent",
            sent_at=now,
            created_at=now,
        )
        db.add(sent)
        db.flush()
        draft.status = "sent"
        draft.sent_message_id = sent.id
        conversation.last_message_at = now
        conversation.last_message_preview = " ".join(draft.body.split())[:140]
        conversation.needs_response = False
        lead.last_contacted_at = now
        activity_service.record(
            db,
            lead,
            activity_type="email_sent",
            summary=f"Email sent: {draft.subject}"[:300],
            actor_type="user",
            actor_membership_id=draft.created_by_membership_id,
            details={"draft_id": str(draft.id), "message_id": str(sent.id)},
        )
        event_service.emit(
            db,
            draft.organization_id,
            "email.sent",
            {"draft_id": str(draft.id), "message_id": str(sent.id), "lead_id": str(lead.id)},
        )
        if draft.created_by_membership_id:
            event_service.notify(
                db,
                organization_id=draft.organization_id,
                recipient_membership_id=draft.created_by_membership_id,
                notification_type="email.sent",
                title=f"Email to {lead.full_name} sent",
                body=draft.subject,
                link=f"/inbox/{conversation.id}",
            )
        db.commit()
        logger.info("Outbound email %s sent", outbound.id)
        return "sent"
