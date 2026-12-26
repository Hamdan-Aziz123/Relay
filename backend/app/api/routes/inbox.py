"""Inbox: conversations, messages, drafts, approvals (Phase 6)."""

import smtplib
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import DbSession, MemberContext, SettingsDep, require
from app.core.errors import AppError
from app.integrations.email.base import get_sender
from app.integrations.email.message import EmailMessage
from app.integrations.email.smtp import ExternalSmtpBlockedError
from app.schemas.ai import QueuedTask
from app.schemas.inbox import (
    ConversationDetail,
    ConversationPage,
    ConversationUpdate,
    DraftDecision,
    DraftGenerate,
    DraftOut,
    DraftRefine,
    DraftReject,
    DraftUpdate,
    InboundEmail,
    InboundResult,
    InboxView,
    ManualDraftCreate,
    MessageOut,
    NoteCreate,
    TestEmailResult,
)
from app.services import ai_task_service, draft_service, inbox_service

router = APIRouter(tags=["inbox"])

Member = Annotated[MemberContext, Depends(require("conversations.view"))]
Admin = Annotated[MemberContext, Depends(require("org.settings"))]
IntegrationsAdmin = Annotated[MemberContext, Depends(require("integrations.manage"))]


def _detail(db: DbSession, member: MemberContext, conversation_id: uuid.UUID) -> ConversationDetail:
    conversation = inbox_service.get_conversation(db, member, conversation_id)
    return inbox_service.detail(db, member, conversation)


# ---------------------------------------------------------------- conversations


@router.get("/conversations", response_model=ConversationPage)
def list_conversations(
    member: Member,
    db: DbSession,
    view: InboxView = "all",
    q: Annotated[str | None, Query(max_length=100)] = None,
    lead_id: uuid.UUID | None = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=5, le=100)] = 25,
) -> ConversationPage:
    return inbox_service.list_conversations(
        db, member, view=view, q=q, lead_id=lead_id, page=page, page_size=page_size
    )


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation_id: uuid.UUID, member: Member, db: DbSession
) -> ConversationDetail:
    return _detail(db, member, conversation_id)


@router.patch("/conversations/{conversation_id}", response_model=ConversationDetail)
def update_conversation(
    conversation_id: uuid.UUID, body: ConversationUpdate, member: Member, db: DbSession
) -> ConversationDetail:
    conversation = inbox_service.update(db, member, conversation_id, body)
    return inbox_service.detail(db, member, conversation)


@router.post("/conversations/{conversation_id}/read", status_code=status.HTTP_204_NO_CONTENT)
def mark_read(conversation_id: uuid.UUID, member: Member, db: DbSession) -> None:
    inbox_service.mark_read(db, member, conversation_id)


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageOut])
def list_messages(conversation_id: uuid.UUID, member: Member, db: DbSession) -> list[MessageOut]:
    return inbox_service.messages(db, member, conversation_id)


@router.post(
    "/conversations/{conversation_id}/notes",
    response_model=list[MessageOut],
    status_code=status.HTTP_201_CREATED,
    summary="Add an internal note (never sent to the customer)",
)
def add_note(
    conversation_id: uuid.UUID, body: NoteCreate, member: Member, db: DbSession
) -> list[MessageOut]:
    inbox_service.add_note(db, member, conversation_id, body.body)
    return inbox_service.messages(db, member, conversation_id)


@router.post(
    "/conversations/{conversation_id}/summarize",
    response_model=QueuedTask,
    status_code=status.HTTP_202_ACCEPTED,
)
def summarize(conversation_id: uuid.UUID, member: Member, db: DbSession) -> QueuedTask:
    conversation = inbox_service.get_conversation(db, member, conversation_id)
    task = ai_task_service.queue_task(
        db,
        organization_id=conversation.organization_id,
        task_type="summary",
        entity_type="conversation",
        entity_id=conversation.id,
        trigger="manual",
        requested_by_membership_id=member.membership.id,
    )
    db.commit()
    return QueuedTask(task_id=task.id, status=task.status)  # type: ignore[arg-type]


# ---------------------------------------------------------------- drafts


@router.post(
    "/conversations/{conversation_id}/drafts",
    response_model=DraftOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Generate a reply with AI (a draft; never sent automatically)",
)
def generate_draft(
    conversation_id: uuid.UUID, body: DraftGenerate, member: Member, db: DbSession
) -> DraftOut:
    draft = draft_service.generate(db, member, conversation_id, body.instructions)
    return draft_service.draft_out(db, draft)


@router.post(
    "/conversations/{conversation_id}/drafts/manual",
    response_model=DraftOut,
    status_code=status.HTTP_201_CREATED,
    summary="Write a reply yourself (same approval rules)",
)
def manual_draft(
    conversation_id: uuid.UUID, body: ManualDraftCreate, member: Member, db: DbSession
) -> DraftOut:
    draft = draft_service.create_manual(db, member, conversation_id, body.subject, body.body)
    return draft_service.draft_out(db, draft)


@router.post("/drafts/{draft_id}/refine", response_model=DraftOut, status_code=202)
def refine_draft(draft_id: uuid.UUID, body: DraftRefine, member: Member, db: DbSession) -> DraftOut:
    draft = draft_service.refine(db, member, draft_id, body.action, body.instructions)
    return draft_service.draft_out(db, draft)


@router.patch("/drafts/{draft_id}", response_model=DraftOut)
def edit_draft(draft_id: uuid.UUID, body: DraftUpdate, member: Member, db: DbSession) -> DraftOut:
    return draft_service.draft_out(db, draft_service.edit(db, member, draft_id, body))


@router.post("/drafts/{draft_id}/submit", response_model=DraftOut)
def submit_draft(draft_id: uuid.UUID, member: Member, db: DbSession) -> DraftOut:
    return draft_service.draft_out(db, draft_service.submit(db, member, draft_id))


@router.post("/drafts/{draft_id}/approve", response_model=DraftOut, summary="Approve and send")
def approve_draft(
    draft_id: uuid.UUID, body: DraftDecision, member: Member, db: DbSession
) -> DraftOut:
    return draft_service.draft_out(db, draft_service.approve(db, member, draft_id, body.comment))


@router.post("/drafts/{draft_id}/reject", response_model=DraftOut)
def reject_draft(draft_id: uuid.UUID, body: DraftReject, member: Member, db: DbSession) -> DraftOut:
    return draft_service.draft_out(db, draft_service.reject(db, member, draft_id, body.comment))


@router.post("/drafts/{draft_id}/withdraw", response_model=DraftOut)
def withdraw_draft(draft_id: uuid.UUID, member: Member, db: DbSession) -> DraftOut:
    return draft_service.draft_out(db, draft_service.withdraw(db, member, draft_id))


@router.post(
    "/drafts/{draft_id}/send",
    response_model=DraftOut,
    summary="Send without approval (only when approval is turned off)",
)
def send_draft(draft_id: uuid.UUID, member: Member, db: DbSession) -> DraftOut:
    return draft_service.draft_out(db, draft_service.send_without_approval(db, member, draft_id))


@router.post("/drafts/{draft_id}/retry-send", response_model=DraftOut)
def retry_send(draft_id: uuid.UUID, member: Member, db: DbSession) -> DraftOut:
    return draft_service.draft_out(db, draft_service.retry_send(db, member, draft_id))


# ---------------------------------------------------------------- local tools


@router.post(
    "/dev/inbound-email",
    response_model=InboundResult,
    status_code=status.HTTP_201_CREATED,
    summary="Customer reply simulator (development only, Admins)",
)
def simulate_inbound(
    body: InboundEmail, member: Admin, db: DbSession, settings: SettingsDep
) -> InboundResult:
    if settings.app_env == "production":
        raise AppError("NOT_FOUND", "Not found.", 404)
    message = inbox_service.receive_email(db, member.organization, body)
    db.commit()
    return InboundResult(conversation_id=message.conversation_id, message_id=message.id)


@router.post("/integrations/email/test", response_model=TestEmailResult)
def send_test_email(member: IntegrationsAdmin, settings: SettingsDep) -> TestEmailResult:
    to = member.user.email
    try:
        get_sender().send(
            EmailMessage(
                to=to,
                subject="Relay test email",
                text="This is a test email from Relay. If you can read it in Mailpit, email works.",
                kind="test",
            )
        )
    except ExternalSmtpBlockedError as exc:
        return TestEmailResult(ok=False, to=to, message=str(exc))
    except (smtplib.SMTPException, OSError):
        return TestEmailResult(
            ok=False, to=to, message=f"Can't reach the mail server at {settings.smtp_host}."
        )
    return TestEmailResult(
        ok=True,
        to=to,
        message="Sent. Open Mailpit to see it.",
        mailpit_url="http://localhost:8025" if settings.app_env != "production" else None,
    )
