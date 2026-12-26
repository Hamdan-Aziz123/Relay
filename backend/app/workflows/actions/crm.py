"""Actions on the lead: assign, notify, note, stage, priority, send the approved email."""

import re
import uuid
from datetime import timedelta
from typing import Literal

from pydantic import field_validator, model_validator
from sqlalchemy import select

from app.core.database import run_after_commit
from app.models import (
    AssignmentGroup,
    EmailDraft,
    Lead,
    Note,
    OrganizationMembership,
    OutboundEmail,
    PipelineStage,
)
from app.services import activity_service, event_service
from app.services.draft_service import UNKNOWN_OUTCOME
from app.workers import queue
from app.workflows.conditions import PRIORITIES
from app.workflows.context import StepContext, StepError, StepResult
from app.workflows.registry import FieldSpec, Handler, NodeConfig, NodeType, register

# ---------------------------------------------------------------- helpers

PLACEHOLDER = re.compile(r"\{\{\s*lead\.([a-z_]+)\s*\}\}")
PLACEHOLDER_HELP = (
    "You can use {{lead.name}}, {{lead.score}}, {{lead.priority}}, {{lead.location}}."
)


def render(text: str, lead: Lead) -> str:
    """Fill {{lead.x}} placeholders from a fixed list (no code is ever run)."""
    values = {
        "name": lead.full_name,
        "first_name": lead.first_name,
        "email": lead.email or "",
        "phone": lead.phone or "",
        "score": "" if lead.score is None else str(lead.score),
        "priority": (lead.priority or "").title(),
        "location": lead.location or "",
        "budget": lead.budget_text
        or (f"PKR {lead.budget_amount:,.0f}" if lead.budget_amount is not None else ""),
        "source": lead.source,
        "stage": lead.stage.name if lead.stage else "",
        "owner": lead.owner.user.full_name if lead.owner else "Unassigned",
    }
    return PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), text)


def _member(ctx: StepContext, member_id: str | None) -> OrganizationMembership | None:
    if not member_id:
        return None
    try:
        key = uuid.UUID(member_id)
    except ValueError:
        return None
    return ctx.db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.id == key,
            OrganizationMembership.organization_id == ctx.organization.id,
            OrganizationMembership.status == "active",
        )
    )


def _uuid_field(value: str | None) -> str | None:
    if value in (None, ""):
        return None
    try:
        return str(uuid.UUID(str(value)))
    except ValueError as exc:
        raise ValueError("Pick from the list") from exc


# ---------------------------------------------------------------- assign


class AssignConfig(NodeConfig):
    mode: Literal["member", "round_robin"] = "round_robin"
    member_id: str | None = None
    group_id: str | None = None
    only_if_unassigned: bool = True

    @field_validator("member_id", "group_id")
    @classmethod
    def ids(cls, value: str | None) -> str | None:
        return _uuid_field(value)

    @model_validator(mode="after")
    def target(self) -> "AssignConfig":
        if self.mode == "member" and not self.member_id:
            raise ValueError("Pick the member to assign to")
        if self.mode == "round_robin" and not self.group_id:
            raise ValueError("Pick an assignment group")
        return self


def _round_robin(ctx: StepContext, group_id: str) -> OrganizationMembership:
    group = ctx.db.scalar(
        select(AssignmentGroup)
        .where(
            AssignmentGroup.id == uuid.UUID(group_id),
            AssignmentGroup.organization_id == ctx.organization.id,
        )
        .with_for_update()  # two runs at once take turns, never the same slot
    )
    if group is None:
        raise StepError("GROUP_NOT_FOUND", "The assignment group was deleted. Pick another one.")
    for _ in range(len(group.member_ids)):
        candidate = group.member_ids[group.next_index % len(group.member_ids)]
        group.next_index = (group.next_index + 1) % max(1, len(group.member_ids))
        member = _member(ctx, candidate)
        if member is not None:
            return member
    raise StepError("GROUP_EMPTY", f"“{group.name}” has no active members.")


def assign_lead(ctx: StepContext, config: AssignConfig) -> StepResult:
    lead = ctx.require_lead()
    if config.only_if_unassigned and lead.owner_membership_id is not None:
        return StepResult(
            output={
                "skipped": "Lead already has an owner",
                "owner": lead.owner.user.full_name if lead.owner else None,
            }
        )
    if ctx.test:
        return StepResult(output={"simulated": True, "would": "Assign the lead"})
    if config.mode == "member":
        member = _member(ctx, config.member_id)
        if member is None:
            raise StepError(
                "MEMBER_NOT_FOUND", "That member left or was deactivated. Pick someone else."
            )
    else:
        assert config.group_id  # noqa: S101 - validated
        member = _round_robin(ctx, config.group_id)
    if lead.owner_membership_id == member.id:
        return StepResult(output={"owner": member.user.full_name, "unchanged": True})
    lead.owner_membership_id = member.id
    lead.owner = member
    lead.version += 1
    activity_service.record(
        ctx.db,
        lead,
        activity_type="assigned",
        summary=f"Assigned to {member.user.full_name} by automation",
        actor_type="system",
        details={"owner_membership_id": str(member.id), "workflow_run_id": str(ctx.run.id)},
    )
    event_service.emit(
        ctx.db,
        lead.organization_id,
        "lead.assigned",
        {"lead_id": str(lead.id), "owner_membership_id": str(member.id)},
    )
    event_service.notify(
        ctx.db,
        organization_id=lead.organization_id,
        recipient_membership_id=member.id,
        notification_type="lead.assigned",
        title=f"New lead assigned to you: {lead.full_name}",
        link=f"/leads/{lead.id}",
    )
    return StepResult(
        output={"owner": member.user.full_name, "owner_membership_id": str(member.id)}
    )


# ---------------------------------------------------------------- notify


class NotifyConfig(NodeConfig):
    recipient: Literal["owner", "member", "managers", "admins"] = "owner"
    member_id: str | None = None
    title: str = "Lead {{lead.name}} needs attention"
    message: str | None = None

    @field_validator("member_id")
    @classmethod
    def ids(cls, value: str | None) -> str | None:
        return _uuid_field(value)

    @model_validator(mode="after")
    def check(self) -> "NotifyConfig":
        self.title = self.title.strip()
        if not self.title or len(self.title) > 160:
            raise ValueError("Title: 1 to 160 characters")
        if self.message is not None:
            self.message = self.message.strip()[:500] or None
        if self.recipient == "member" and not self.member_id:
            raise ValueError("Pick the member to notify")
        return self


def notify_member(ctx: StepContext, config: NotifyConfig) -> StepResult:
    lead = ctx.require_lead()
    title = render(config.title, lead)[:160]
    body = render(config.message, lead)[:500] if config.message else None
    if ctx.test:
        return StepResult(
            output={"simulated": True, "would": f"Notify {config.recipient}: {title}"}
        )
    link = f"/leads/{lead.id}"
    if config.recipient in ("owner", "member"):
        member = lead.owner if config.recipient == "owner" else _member(ctx, config.member_id)
        if member is not None:
            event_service.notify(
                ctx.db,
                organization_id=lead.organization_id,
                recipient_membership_id=member.id,
                notification_type="workflow.notify",
                title=title,
                body=body,
                link=link,
            )
            return StepResult(output={"notified": member.user.full_name, "title": title})
    # managers / admins, or the owner/member fallback when nobody is assigned
    permission = "org.settings" if config.recipient == "admins" else "leads.assign"
    event_service.notify_permission_holders(
        ctx.db,
        organization_id=lead.organization_id,
        permission=permission,
        notification_type="workflow.notify",
        title=title,
        body=body,
        link=link,
    )
    who = "admins" if config.recipient == "admins" else "managers"
    return StepResult(output={"notified": who, "title": title})


# ---------------------------------------------------------------- note


class NoteConfig(NodeConfig):
    body: str = "Needs manual review: {{lead.name}}"

    @field_validator("body")
    @classmethod
    def size(cls, value: str) -> str:
        value = value.strip()
        if not 1 <= len(value) <= 2000:
            raise ValueError("Note: 1 to 2000 characters")
        return value


def add_note(ctx: StepContext, config: NoteConfig) -> StepResult:
    lead = ctx.require_lead()
    body = render(config.body, lead)
    if ctx.test:
        return StepResult(output={"simulated": True, "would": f"Add note: {body[:80]}"})
    note = Note(organization_id=lead.organization_id, lead_id=lead.id, body=f"🤖 {body}")
    ctx.db.add(note)
    activity_service.record(
        ctx.db,
        lead,
        activity_type="note_added",
        summary=f"Automation added a note: {body}"[:300],
        actor_type="system",
        details={"workflow_run_id": str(ctx.run.id)},
    )
    ctx.db.flush()
    return StepResult(output={"note_id": str(note.id)})


# ---------------------------------------------------------------- stage


class StageConfig(NodeConfig):
    stage_id: str | None = None
    lost_reason: str | None = None

    @field_validator("stage_id")
    @classmethod
    def ids(cls, value: str | None) -> str | None:
        return _uuid_field(value)

    @model_validator(mode="after")
    def check(self) -> "StageConfig":
        if not self.stage_id:
            raise ValueError("Pick a stage")
        if self.lost_reason is not None:
            self.lost_reason = self.lost_reason.strip()[:200] or None
        return self


def update_stage(ctx: StepContext, config: StageConfig) -> StepResult:
    from app.services import pipeline_service  # avoid an import cycle

    lead = ctx.require_lead()
    assert config.stage_id  # noqa: S101 - validated
    target = ctx.db.scalar(
        select(PipelineStage).where(
            PipelineStage.id == uuid.UUID(config.stage_id),
            PipelineStage.organization_id == lead.organization_id,
        )
    )
    if target is None:
        raise StepError("STAGE_NOT_FOUND", "That stage was deleted. Pick another one.")
    if target.id == lead.stage_id:
        return StepResult(output={"stage": target.name, "unchanged": True})
    if lead.stage.is_terminal:
        return StepResult(
            output={"skipped": f"Lead is already {lead.stage.name}; reopen it by hand."}
        )
    if target.pipeline_id != lead.pipeline_id:
        return StepResult(output={"skipped": "That stage belongs to another pipeline."})
    if target.kind == "lost" and not config.lost_reason:
        raise StepError(
            "LOST_REASON_REQUIRED", "Moving to Lost needs a reason in the step settings."
        )
    if ctx.test:
        return StepResult(output={"simulated": True, "would": f"Move to {target.name}"})
    previous = pipeline_service.apply_stage_change(
        ctx.db, None, lead, target, lost_reason=config.lost_reason
    )
    return StepResult(output={"from": previous.name, "to": target.name})


# ---------------------------------------------------------------- priority


class PriorityConfig(NodeConfig):
    priority: Literal["low", "medium", "high"] = "high"


def set_priority(ctx: StepContext, config: PriorityConfig) -> StepResult:
    lead = ctx.require_lead()
    if lead.priority == config.priority:
        return StepResult(output={"priority": config.priority, "unchanged": True})
    if ctx.test:
        return StepResult(output={"simulated": True, "would": f"Set priority to {config.priority}"})
    old = lead.priority
    lead.priority = config.priority
    lead.version += 1
    activity_service.record(
        ctx.db,
        lead,
        activity_type="priority_changed",
        summary=f"Priority: {(old or 'none').title()} → {config.priority.title()} (automation)",
        actor_type="system",
        details={"from": old, "to": config.priority, "workflow_run_id": str(ctx.run.id)},
    )
    event_service.emit(
        ctx.db,
        lead.organization_id,
        "lead.priority_changed",
        {"lead_id": str(lead.id), "from": old, "to": config.priority},
    )
    return StepResult(output={"from": old, "to": config.priority})


# ---------------------------------------------------------------- send the approved email

SEND_POLL = timedelta(seconds=10)


class NoConfig(NodeConfig):
    pass


def send_email(ctx: StepContext, config: NoConfig) -> StepResult:
    """Sends nothing itself: waits for the approved draft's email to be delivered.

    Approving a draft (Inbox or run page) creates one outbound_emails row with the
    idempotency key `draft:<id>:v<version>`; the email worker sends it exactly once.
    This step reports the result, and "Retry" puts that same row back in the queue,
    so a retried run can never send a second email.
    """
    ctx.require_lead()
    draft_id = ctx.previous_uuid("draft_id")
    if ctx.test:
        return StepResult(
            output={"simulated": True, "would": "Send the approved draft (test runs never send)"}
        )
    draft = ctx.db.get(EmailDraft, draft_id) if draft_id else None
    if draft is None:
        raise StepError(
            "NO_DRAFT", "There's no draft to send. Put “Write reply draft” before this step."
        )
    if draft.status in ("generating", "draft", "submitted"):
        raise StepError("DRAFT_NOT_APPROVED", "This draft was not approved, so it can't be sent.")
    if draft.status in ("rejected", "withdrawn"):
        raise StepError("DRAFT_NOT_APPROVED", f"This draft was {draft.status}; nothing was sent.")
    key = f"draft:{draft.id}:v{draft.version}"
    outbound = ctx.db.scalar(select(OutboundEmail).where(OutboundEmail.idempotency_key == key))
    if outbound is None:
        if draft.status == "sent":
            return StepResult(output={"sent": True, "idempotency_key": key})
        raise StepError(
            "NO_OUTBOUND", "The approved email wasn't queued. Retry the step.", retryable=True
        )
    info = {
        "to": outbound.to_address,
        "message_id": outbound.message_id,
        "idempotency_key": key,
        "attempts": outbound.attempts,
    }
    if outbound.status == "sent":
        return StepResult(
            output={
                "sent": True,
                **info,
                "sent_at": outbound.sent_at.isoformat() if outbound.sent_at else None,
            }
        )
    if outbound.status == "failed":
        if ctx.state.pop("manual_retry", False) and outbound.last_error != UNKNOWN_OUTCOME:
            outbound.status = "queued"
            outbound.attempts = 0
            outbound.last_error = None
            draft.status = "sending"
            draft.error_message = None
            outbound_id = str(outbound.id)
            run_after_commit(ctx.db, lambda: queue.enqueue_outbound(outbound_id))
            return StepResult(wait=SEND_POLL, output=info)
        error = outbound.last_error or ""
        if error == UNKNOWN_OUTCOME:
            raise StepError(
                "EMAIL_OUTCOME_UNKNOWN",
                "The worker stopped while sending, so Relay doesn't know if the email left. "
                "Check Mailpit; if it isn't there, use Retry send in the Inbox.",
                output=info,
            )
        code = "EMAIL_PROVIDER_TIMEOUT" if "could not reach" in error else "EMAIL_SEND_FAILED"
        raise StepError(
            code,
            "The email server didn't answer after 3 attempts. Nothing was sent. "
            "Fix the mail server (or turn off “Simulate email outage”), then retry.",
            technical=f"outbound={outbound.id} last_error={error}",
            attempts=(outbound.attempts, 3),
            output=info,
        )
    return StepResult(wait=SEND_POLL, output=info)  # queued or sending


def _action(
    key: str,
    label: str,
    description: str,
    fn: Handler,
    model: type[NodeConfig],
    fields: tuple[FieldSpec, ...] = (),
) -> None:
    register(
        NodeType(
            key=key,
            kind="action",
            label=label,
            description=description,
            group="Actions",
            config_model=model,
            fields=fields,
            handler=fn,
        )
    )


_action(
    "action.assign_lead",
    "Assign lead",
    "To a specific person, or take turns within a group (round-robin).",
    assign_lead,
    AssignConfig,
    (
        FieldSpec(
            "mode",
            "Assign to",
            "select",
            options=(("round_robin", "Take turns in a group"), ("member", "A specific person")),
        ),
        FieldSpec("group_id", "Group", "group", required=True, show_if=("mode", "round_robin")),
        FieldSpec("member_id", "Person", "member", required=True, show_if=("mode", "member")),
        FieldSpec("only_if_unassigned", "Only if the lead has no owner", "boolean"),
    ),
)
_action(
    "action.send_email",
    "Send approved email",
    "Sends the approved draft once. Needs an approval step before it.",
    send_email,
    NoConfig,
)
_action(
    "action.notify",
    "Notify team",
    "An in-app notification to the owner, a person, managers or admins.",
    notify_member,
    NotifyConfig,
    (
        FieldSpec(
            "recipient",
            "Send to",
            "select",
            options=(
                ("owner", "Lead owner"),
                ("member", "A specific person"),
                ("managers", "All managers"),
                ("admins", "All admins"),
            ),
        ),
        FieldSpec("member_id", "Person", "member", required=True, show_if=("recipient", "member")),
        FieldSpec("title", "Title", "text", required=True, help=PLACEHOLDER_HELP),
        FieldSpec("message", "Message", "textarea"),
    ),
)
_action(
    "action.add_note",
    "Add note",
    "Adds a note to the lead (marked as written by automation).",
    add_note,
    NoteConfig,
    (FieldSpec("body", "Note", "textarea", required=True, help=PLACEHOLDER_HELP),),
)
_action(
    "action.update_stage",
    "Move to stage",
    "Moves the lead in the pipeline (same rules as the board).",
    update_stage,
    StageConfig,
    (
        FieldSpec("stage_id", "Stage", "stage", required=True),
        FieldSpec("lost_reason", "Reason (only for Lost)", "text"),
    ),
)
_action(
    "action.set_priority",
    "Set priority",
    "Low, medium or high.",
    set_priority,
    PriorityConfig,
    (FieldSpec("priority", "Priority", "select", options=PRIORITIES),),
)
