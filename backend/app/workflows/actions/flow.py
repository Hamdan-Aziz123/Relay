"""Flow steps: human approval, wait, and a step that fails on purpose (for practice)."""

import uuid
from datetime import datetime, timedelta
from typing import Literal

from pydantic import model_validator
from sqlalchemy import select

from app.models import Approval, EmailDraft, OrganizationMembership
from app.services import activity_service, event_service
from app.workflows.context import StepContext, StepError, StepResult
from app.workflows.registry import FieldSpec, NodeConfig, NodeType, register

# ---------------------------------------------------------------- approval

APPROVAL_POLL = timedelta(seconds=30)
ROLE_RANK = {"sales_agent": 1, "sales_manager": 2, "admin": 3, "owner": 4}
ROLE_LABEL = {"sales_manager": "a Sales Manager or above", "admin": "an Admin or the Owner"}


class ApprovalConfig(NodeConfig):
    approver_role: Literal["sales_manager", "admin"] = "sales_manager"
    timeout_hours: int = 24
    on_timeout: Literal["escalate", "reject"] = "escalate"
    instructions: str | None = None

    @model_validator(mode="after")
    def check(self) -> "ApprovalConfig":
        if not 1 <= self.timeout_hours <= 168:
            raise ValueError("Timeout: 1 to 168 hours")
        if self.instructions is not None:
            self.instructions = self.instructions.strip()[:300] or None
        return self


def can_decide(
    role_key: str, config: ApprovalConfig, permissions: dict[str, str] | None = None
) -> bool:
    """System roles by rank; a custom role by what it may do (Phase 9)."""
    if role_key in ROLE_RANK:
        return ROLE_RANK[role_key] >= ROLE_RANK[config.approver_role]
    needed = "org.settings" if config.approver_role == "admin" else "drafts.approve"
    return (permissions or {}).get(needed) == "all"


def _submit_draft(ctx: StepContext, draft: EmailDraft) -> None:
    """Same as Inbox → Submit for approval, done by the automation."""
    lead = ctx.require_lead()
    if not draft.subject.strip() or not draft.body.strip():
        raise StepError("DRAFT_EMPTY", "The draft is empty. Write it in the Inbox, then retry.")
    draft.status = "submitted"
    draft.submitted_at = ctx.now
    activity_service.record(
        ctx.db,
        lead,
        activity_type="draft_submitted",
        summary=f"Email draft submitted for approval by automation: {draft.subject}"[:300],
        actor_type="system",
        details={"draft_id": str(draft.id), "version": draft.version},
    )
    event_service.emit(
        ctx.db, draft.organization_id, "draft.submitted", {"draft_id": str(draft.id)}
    )
    event_service.notify_permission_holders(
        ctx.db,
        organization_id=draft.organization_id,
        permission="drafts.approve",
        notification_type="draft.submitted",
        title=f"Email to {lead.full_name} is waiting for approval",
        body=draft.subject,
        link=f"/automations/runs/{ctx.run.id}",
    )


def _decider_name(ctx: StepContext, member_id: str | uuid.UUID | None) -> str | None:
    if not member_id:
        return None
    member = ctx.db.get(OrganizationMembership, uuid.UUID(str(member_id)))
    return member.user.full_name if member else None


def approval(ctx: StepContext, config: ApprovalConfig) -> StepResult:
    lead = ctx.require_lead()
    if ctx.test:
        return StepResult(
            output={
                "simulated": True,
                "would": f"Wait for approval by {ROLE_LABEL[config.approver_role]}",
            },
            handle="approved",
        )
    if "requested_at" not in ctx.state:
        ctx.state["requested_at"] = ctx.now.isoformat()
        draft_id = ctx.previous_uuid("draft_id")
        draft = ctx.db.get(EmailDraft, draft_id) if draft_id else None
        if draft is not None:
            ctx.state["draft_id"] = str(draft.id)
            if draft.status == "draft":
                _submit_draft(ctx, draft)
        else:
            event_service.notify_permission_holders(
                ctx.db,
                organization_id=lead.organization_id,
                permission="org.settings" if config.approver_role == "admin" else "leads.assign",
                notification_type="workflow.approval",
                title=f"Approval needed: {ctx.run.workflow.name} · {lead.full_name}",
                body=config.instructions,
                link=f"/automations/runs/{ctx.run.id}",
            )
        return StepResult(
            wait=APPROVAL_POLL,
            awaiting_approval=True,
            output={
                "waiting_for": ROLE_LABEL[config.approver_role],
                "draft_id": ctx.state.get("draft_id"),
            },
        )

    decision: str | None = None
    decided_by: str | None = None
    comment: str | None = None
    if ctx.state.get("draft_id"):
        draft = ctx.db.get(EmailDraft, uuid.UUID(ctx.state["draft_id"]))
        if draft is None:
            raise StepError("DRAFT_MISSING", "The draft was deleted.")
        if draft.status in ("approved", "sending", "sent", "failed"):
            decision = "approved"
        elif draft.status in ("rejected", "withdrawn"):
            decision = "rejected"
        if decision:
            row = ctx.db.scalar(
                select(Approval)
                .where(Approval.draft_id == draft.id)
                .order_by(Approval.decided_at.desc())
                .limit(1)
            )
            if row is not None:
                decided_by = _decider_name(ctx, row.decided_by_membership_id)
                comment = row.comment
    elif ctx.state.get("decision"):
        decision = ctx.state["decision"]
        decided_by = _decider_name(ctx, ctx.state.get("decided_by"))
        comment = ctx.state.get("comment")

    if decision:
        return StepResult(
            output={
                "decision": decision,
                "decided_by": decided_by,
                "comment": comment,
                "draft_id": ctx.state.get("draft_id"),
            },
            handle=decision,
        )

    requested = datetime.fromisoformat(ctx.state["requested_at"])
    if ctx.now - requested > timedelta(hours=config.timeout_hours):
        if config.on_timeout == "reject":
            if ctx.state.get("draft_id"):
                draft = ctx.db.get(EmailDraft, uuid.UUID(ctx.state["draft_id"]))
                if draft is not None and draft.status == "submitted":
                    draft.status = "withdrawn"
            return StepResult(
                output={
                    "decision": "rejected",
                    "timed_out": True,
                    "comment": f"No decision within {config.timeout_hours} h",
                },
                handle="rejected",
            )
        if not ctx.state.get("escalated"):
            ctx.state["escalated"] = ctx.now.isoformat()
            event_service.notify_permission_holders(
                ctx.db,
                organization_id=lead.organization_id,
                permission="org.settings",
                notification_type="workflow.approval_overdue",
                title=f"Approval overdue ({config.timeout_hours} h): {lead.full_name}",
                body=ctx.run.workflow.name,
                link=f"/automations/runs/{ctx.run.id}",
            )
    return StepResult(wait=APPROVAL_POLL, awaiting_approval=True)


# ---------------------------------------------------------------- delay

UNITS = {"minutes": 60, "hours": 3600, "days": 86400}


class DelayConfig(NodeConfig):
    amount: int = 1
    unit: Literal["minutes", "hours", "days"] = "hours"

    @model_validator(mode="after")
    def check(self) -> "DelayConfig":
        seconds = self.amount * UNITS[self.unit]
        if self.amount < 1 or seconds > 30 * 86400:
            raise ValueError("Wait between 1 minute and 30 days")
        return self

    @property
    def delta(self) -> timedelta:
        return timedelta(seconds=self.amount * UNITS[self.unit])


def delay(ctx: StepContext, config: DelayConfig) -> StepResult:
    label = f"{config.amount} {config.unit if config.amount != 1 else config.unit.rstrip('s')}"
    if ctx.test:
        return StepResult(output={"simulated": True, "would": f"Wait {label}"})
    until = ctx.state.get("until")
    if not until:
        ctx.state["until"] = (ctx.now + config.delta).isoformat()
        return StepResult(wait=config.delta, output={"until": ctx.state["until"]})
    end = datetime.fromisoformat(until)
    if ctx.now >= end:
        return StepResult(output={"waited": label})
    return StepResult(wait=end - ctx.now)


# ---------------------------------------------------------------- demo failure


class DemoFailConfig(NodeConfig):
    mode: Literal["always", "succeed_on_third"] = "always"


def demo_fail(ctx: StepContext, config: DemoFailConfig) -> StepResult:
    if ctx.test:
        return StepResult(output={"simulated": True, "would": "Fail on purpose"})
    if config.mode == "succeed_on_third" and ctx.step.attempt >= 3:
        return StepResult(output={"ok": True, "attempt": ctx.step.attempt})
    raise StepError(
        "DEMO_FAILURE",
        "This step fails on purpose so you can practise retries.",
        retryable=True,
        technical=f"dev.demo_fail raised DEMO_FAILURE on attempt {ctx.step.attempt}",
    )


register(
    NodeType(
        key="flow.approval",
        kind="approval",
        label="Human approval",
        description="Waits for a person. If a draft came before, approving it sends it.",
        group="Flow",
        config_model=ApprovalConfig,
        fields=(
            FieldSpec(
                "approver_role",
                "Who can approve",
                "select",
                options=(("sales_manager", "Sales Manager or above"), ("admin", "Admin or Owner")),
            ),
            FieldSpec("timeout_hours", "Timeout (hours)", "number", min=1, max=168),
            FieldSpec(
                "on_timeout",
                "If nobody decides",
                "select",
                options=(
                    ("escalate", "Remind admins, keep waiting"),
                    ("reject", "Treat as rejected"),
                ),
            ),
            FieldSpec("instructions", "Note for the approver", "textarea"),
        ),
        handles=("approved", "rejected"),
        handler=approval,
    )
)
register(
    NodeType(
        key="flow.delay",
        kind="flow",
        label="Wait",
        description="Pause the run for minutes, hours or days.",
        group="Flow",
        config_model=DelayConfig,
        fields=(
            FieldSpec("amount", "Wait", "number", min=1, max=720),
            FieldSpec(
                "unit",
                "Unit",
                "select",
                options=(("minutes", "Minutes"), ("hours", "Hours"), ("days", "Days")),
            ),
        ),
        handler=delay,
    )
)
register(
    NodeType(
        key="dev.demo_fail",
        kind="action",
        label="Demo: fail on purpose",
        description="Practice retries. Hidden in production.",
        group="Developer",
        config_model=DemoFailConfig,
        fields=(
            FieldSpec(
                "mode",
                "Behaviour",
                "select",
                options=(("always", "Always fail"), ("succeed_on_third", "Succeed on attempt 3")),
            ),
        ),
        handler=demo_fail,
        dev_only=True,
    )
)
