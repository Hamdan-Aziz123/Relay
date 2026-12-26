"""Conversations and messages (Inbox board).

- Every inquiry with a message becomes an inbound message in the lead's
  conversation (created on first use), so the inbox shows the whole history.
- Customer replies arrive through `receive_email` (the reply simulator now, an
  IMAP adapter later) and are threaded by In-Reply-To, then by the sender's lead.
- Who sees what: `conversations.view` with scope "assigned" limits a Sales
  Agent to conversations of leads assigned to them.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.context import MemberContext
from app.core.errors import AppError
from app.core.queries import escape_like
from app.models import (
    AITask,
    Conversation,
    EmailDraft,
    Inquiry,
    Lead,
    Message,
    Organization,
    OrganizationMembership,
)
from app.schemas.inbox import (
    ConversationDetail,
    ConversationListItem,
    ConversationPage,
    ConversationUpdate,
    InboundEmail,
    InboxView,
    LeadBrief,
    MessageOut,
)
from app.services import activity_service, event_service
from app.services.lead_service import _member_ref, _stage_out
from app.services.normalization import normalize_email

ACTIVE_DRAFT_STATUSES = ("generating", "draft", "submitted", "approved", "sending")


def _now() -> datetime:
    return datetime.now(UTC)


def _preview(text: str) -> str:
    return " ".join(text.split())[:140]


# ---------------------------------------------------------------- writing


def conversation_for_lead(db: Session, lead: Lead, subject: str | None = None) -> Conversation:
    """The lead's latest conversation, or a new one."""
    conversation = db.scalar(
        select(Conversation)
        .where(Conversation.lead_id == lead.id)
        .order_by(Conversation.last_message_at.desc())
        .limit(1)
    )
    if conversation is not None:
        return conversation
    conversation = Conversation(
        organization_id=lead.organization_id,
        lead_id=lead.id,
        subject=(subject or lead.interest or f"Inquiry from {lead.full_name}")[:300],
        channel="form",
        last_message_at=_now(),
    )
    db.add(conversation)
    db.flush()
    return conversation


def add_inbound(
    db: Session,
    conversation: Conversation,
    *,
    body: str,
    from_address: str | None,
    subject: str | None,
    inquiry_id: uuid.UUID | None = None,
    email_message_id: str | None = None,
    in_reply_to: str | None = None,
) -> Message:
    now = _now()
    message = Message(
        organization_id=conversation.organization_id,
        conversation_id=conversation.id,
        direction="inbound",
        from_address=from_address,
        subject=(subject or conversation.subject)[:300],
        body_text=body[:20000],
        inquiry_id=inquiry_id,
        email_message_id=email_message_id,
        in_reply_to=in_reply_to,
        created_at=now,
    )
    db.add(message)
    conversation.last_message_at = now
    conversation.last_message_preview = _preview(body)
    conversation.unread_count += 1
    conversation.needs_response = True
    if conversation.status != "open":
        conversation.status = "open"  # a new customer message reopens the thread
    db.flush()
    event_service.emit(
        db,
        conversation.organization_id,
        "message.received",
        {"message_id": str(message.id), "conversation_id": str(conversation.id)},
    )
    return message


def record_inquiry(db: Session, lead: Lead, inquiry: Inquiry) -> Message | None:
    """Called by lead capture: a customer's inquiry message becomes an inbound message.

    Leads typed in by the team (created_by set) are not customer emails, so they
    don't start a conversation.
    """
    if inquiry.created_by_membership_id is not None:
        return None
    if not inquiry.message or not inquiry.message.strip():
        return None
    conversation = conversation_for_lead(db, lead, inquiry.interest)
    return add_inbound(
        db,
        conversation,
        body=inquiry.message,
        from_address=inquiry.email,
        subject=inquiry.interest or "Website inquiry",
        inquiry_id=inquiry.id,
    )


def receive_email(db: Session, organization: Organization, body: InboundEmail) -> Message:
    """A customer email arrives: find its conversation and add it."""
    conversation: Conversation | None = None
    if body.conversation_id is not None:
        conversation = db.scalar(
            select(Conversation).where(
                Conversation.id == body.conversation_id,
                Conversation.organization_id == organization.id,
            )
        )
    if conversation is None and body.in_reply_to:
        replied = db.scalar(
            select(Message).where(
                Message.organization_id == organization.id,
                Message.email_message_id == body.in_reply_to.strip(),
            )
        )
        if replied is not None:
            conversation = db.get(Conversation, replied.conversation_id)
    lead: Lead | None = None
    if conversation is None:
        lead = db.scalar(
            select(Lead).where(
                Lead.organization_id == organization.id,
                Lead.email_normalized == normalize_email(str(body.from_email)),
            )
        )
        if lead is None:
            raise AppError(
                "LEAD_NOT_FOUND",
                "No lead has this email address. Add the lead first, then simulate a reply.",
                404,
            )
        conversation = conversation_for_lead(db, lead, body.subject or None)
    else:
        lead = conversation.lead
    message = add_inbound(
        db,
        conversation,
        body=body.body,
        from_address=str(body.from_email),
        subject=body.subject or f"Re: {conversation.subject}",
        email_message_id=f"<inbound-{uuid.uuid4()}@customer.local>",
        in_reply_to=body.in_reply_to,
    )
    if lead.archived_at is not None:
        lead.archived_at = None
    activity_service.record(
        db,
        lead,
        activity_type="email_received",
        summary=f"Customer replied: {_preview(body.body)[:80]}",
        actor_type="customer",
        details={"conversation_id": str(conversation.id), "message_id": str(message.id)},
    )
    if lead.owner_membership_id:
        event_service.notify(
            db,
            organization_id=organization.id,
            recipient_membership_id=lead.owner_membership_id,
            notification_type="message.received",
            title=f"New reply from {lead.full_name}",
            body=_preview(body.body),
            link=f"/inbox/{conversation.id}",
        )
    return message


def add_note(db: Session, member: MemberContext, conversation_id: uuid.UUID, body: str) -> Message:
    conversation = get_conversation(db, member, conversation_id)
    message = Message(
        organization_id=conversation.organization_id,
        conversation_id=conversation.id,
        direction="internal_note",
        author_membership_id=member.membership.id,
        body_text=body,
        created_at=_now(),
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    return message


# ---------------------------------------------------------------- reading


def _visible(query: Select[Any], member: MemberContext) -> Select[Any]:
    query = query.join(Lead, Lead.id == Conversation.lead_id).where(
        Conversation.organization_id == member.organization.id
    )
    if member.scope("conversations.view") != "all":
        query = query.where(Lead.owner_membership_id == member.membership.id)
    return query


def get_conversation(
    db: Session, member: MemberContext, conversation_id: uuid.UUID
) -> Conversation:
    if member.scope("conversations.view") is None:
        raise AppError("PERMISSION_DENIED", "You don't have permission to do this.", 403)
    conversation = db.scalar(
        _visible(select(Conversation), member).where(Conversation.id == conversation_id)
    )
    if conversation is None:
        raise AppError("CONVERSATION_NOT_FOUND", "Conversation not found.", 404)
    return conversation


def lead_brief(lead: Lead) -> LeadBrief:
    return LeadBrief(
        id=lead.id,
        full_name=lead.full_name,
        email=lead.email,
        phone=lead.phone,
        company_name=lead.company_name,
        location=lead.location,
        budget_amount=float(lead.budget_amount) if lead.budget_amount is not None else None,
        budget_currency=lead.budget_currency,
        score=lead.score,
        priority=lead.priority,
        qualification_status=lead.qualification_status,
        stage=_stage_out(lead.stage),
        owner=_member_ref(lead.owner),
    )


def _apply_view(query: Select[Any], member: MemberContext, view: InboxView) -> Select[Any]:
    if view == "archived":
        return query.where(Conversation.status == "archived")
    query = query.where(Conversation.status != "archived")
    if view == "unread":
        query = query.where(Conversation.unread_count > 0)
    elif view == "mine":
        query = query.where(Lead.owner_membership_id == member.membership.id)
    elif view == "needs_response":
        query = query.where(Conversation.needs_response.is_(True))
    return query


def list_conversations(
    db: Session,
    member: MemberContext,
    *,
    view: InboxView,
    q: str | None,
    lead_id: uuid.UUID | None,
    page: int,
    page_size: int,
) -> ConversationPage:
    if member.scope("conversations.view") is None:
        raise AppError("PERMISSION_DENIED", "You don't have permission to do this.", 403)
    base = _visible(select(Conversation), member)
    if q:
        pattern = f"%{escape_like(q.strip())}%"
        base = base.where(
            or_(
                Lead.full_name.ilike(pattern, escape="\\"),
                Lead.email.ilike(pattern, escape="\\"),
                Conversation.subject.ilike(pattern, escape="\\"),
                Conversation.last_message_preview.ilike(pattern, escape="\\"),
            )
        )
    if lead_id is not None:
        base = base.where(Conversation.lead_id == lead_id)

    counts: dict[str, int] = {}
    for name in ("all", "unread", "mine", "needs_response", "archived"):
        counted = _apply_view(base, member, name)  # type: ignore[arg-type]
        counts[name] = db.scalar(select(func.count()).select_from(counted.subquery())) or 0

    query = _apply_view(base, member, view)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = list(
        db.scalars(
            query.order_by(Conversation.last_message_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).unique()
    )
    pending = (
        set(
            db.scalars(
                select(EmailDraft.conversation_id).where(
                    EmailDraft.conversation_id.in_([c.id for c in rows]),
                    EmailDraft.status == "submitted",
                )
            )
        )
        if rows
        else set()
    )
    return ConversationPage(
        items=[
            ConversationListItem(
                id=c.id,
                subject=c.subject,
                status=c.status,
                lead=lead_brief(c.lead),
                last_message_at=c.last_message_at,
                last_message_preview=c.last_message_preview,
                unread_count=c.unread_count,
                needs_response=c.needs_response,
                sentiment_latest=c.sentiment_latest,
                has_pending_approval=c.id in pending,
            )
            for c in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
        counts=counts,
    )


def messages(db: Session, member: MemberContext, conversation_id: uuid.UUID) -> list[MessageOut]:
    conversation = get_conversation(db, member, conversation_id)
    rows = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at)
        )
    )
    author_ids = {m.author_membership_id for m in rows if m.author_membership_id}
    authors = (
        {
            m.id: m
            for m in db.scalars(
                select(OrganizationMembership).where(OrganizationMembership.id.in_(author_ids))
            )
        }
        if author_ids
        else {}
    )
    return [
        MessageOut(
            id=m.id,
            direction=m.direction,  # type: ignore[arg-type]
            author=_member_ref(authors.get(m.author_membership_id))
            if m.author_membership_id
            else None,
            from_address=m.from_address,
            to_address=m.to_address,
            subject=m.subject,
            body_text=m.body_text,
            sentiment=m.sentiment,
            sentiment_confidence=float(m.sentiment_confidence)
            if m.sentiment_confidence is not None
            else None,
            delivery_status=m.delivery_status,
            sent_at=m.sent_at,
            created_at=m.created_at,
        )
        for m in rows
    ]


def detail(db: Session, member: MemberContext, conversation: Conversation) -> ConversationDetail:
    from app.services import draft_service  # draft_service imports this module

    summary_task = db.scalar(
        select(AITask)
        .where(AITask.entity_id == conversation.id, AITask.type == "summary")
        .order_by(AITask.created_at.desc())
        .limit(1)
    )
    summary_status = None
    if summary_task is not None and summary_task.status in ("queued", "running", "failed"):
        summary_status = summary_task.status
    return ConversationDetail(
        id=conversation.id,
        subject=conversation.subject,
        status=conversation.status,
        lead=lead_brief(conversation.lead),
        unread_count=conversation.unread_count,
        needs_response=conversation.needs_response,
        sentiment_latest=conversation.sentiment_latest,
        summary=conversation.summary,
        summary_updated_at=conversation.summary_updated_at,
        summary_status=summary_status,
        active_draft=draft_service.active_draft_out(db, conversation),
        permissions=draft_service.permissions(db, member, conversation),
        simulator_enabled=get_settings().app_env != "production"
        and member.scope("org.settings") == "all",
        created_at=conversation.created_at,
    )


def mark_read(db: Session, member: MemberContext, conversation_id: uuid.UUID) -> None:
    conversation = get_conversation(db, member, conversation_id)
    if conversation.unread_count:
        conversation.unread_count = 0
        db.commit()


def update(
    db: Session, member: MemberContext, conversation_id: uuid.UUID, body: ConversationUpdate
) -> Conversation:
    conversation = get_conversation(db, member, conversation_id)
    if body.status is not None:
        conversation.status = body.status
        if body.status != "open":
            conversation.needs_response = False
    if body.needs_response is not None:
        conversation.needs_response = body.needs_response
    db.commit()
    db.refresh(conversation)
    return conversation
