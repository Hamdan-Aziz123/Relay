"""AI steps: qualify, analyse sentiment, summarise, write a draft.

The AI runs in the separate AI worker (one job at a time). A step queues the AI
job, then *waits*: the engine checks back every 10 seconds until the job is done.
If an AI job for the same thing is already queued (for example the automatic
qualification of a new lead), the step reuses it instead of starting another.
"""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import select

from app.core.database import run_after_commit
from app.models import AITask, Conversation, EmailDraft, LeadQualification, Message
from app.services import ai_task_service, inbox_service
from app.workers import queue
from app.workflows.context import StepContext, StepError, StepResult
from app.workflows.registry import FieldSpec, Handler, NodeConfig, NodeType, register

POLL = timedelta(seconds=10)
MAX_WAIT = timedelta(minutes=20)
DONE = ("succeeded", "needs_review")
ACTIVE_DRAFT = ("generating", "draft", "submitted", "approved", "sending")


class NoConfig(NodeConfig):
    pass


class DraftConfig(NodeConfig):
    instructions: str | None = None

    def model_post_init(self, _: object) -> None:
        if self.instructions is not None:
            self.instructions = self.instructions.strip()[:500] or None


def _start_waiting(ctx: StepContext, **state: str) -> StepResult:
    ctx.state.update(state, since=ctx.now.isoformat())
    return StepResult(wait=POLL, output={k: v for k, v in state.items()})


def _too_long(ctx: StepContext) -> bool:
    since = ctx.state.get("since")
    return bool(since) and ctx.now - datetime.fromisoformat(since) > MAX_WAIT


def _task(ctx: StepContext) -> AITask | None:
    task_id = ctx.state.get("task_id")
    return ctx.db.get(AITask, uuid.UUID(task_id)) if task_id else None


def _failed(ctx: StepContext, task: AITask, what: str) -> StepError:
    ctx.state.clear()
    return StepError(
        "AI_TASK_FAILED",
        f"The AI couldn't {what}: {task.error_message or 'unknown error'}",
        retryable=True,
        technical=f"ai_task={task.id} code={task.error_code} message={task.error_message}",
    )


def _timeout(ctx: StepContext) -> StepError:
    ctx.state.clear()
    return StepError(
        "AI_TIMEOUT",
        "The AI didn't answer within 20 minutes. Is the AI worker running (make logs-ai)?",
        retryable=True,
    )


# ---------------------------------------------------------------- qualify


def _qualification_output(q: LeadQualification) -> dict[str, object]:
    return {
        "score": q.score,
        "priority": q.priority,
        "status": q.status,
        "intent": (q.extracted or {}).get("intent"),
        "summary": q.summary,
        "missing_info": q.missing_info,
    }


def qualify_lead(ctx: StepContext, config: NoConfig) -> StepResult:
    lead = ctx.require_lead()
    if ctx.test:
        return StepResult(
            output={
                "simulated": True,
                "would": "Ask the AI to read the inquiry, fill the lead details and score it",
                "score": lead.score,
                "priority": lead.priority,
            }
        )
    task = _task(ctx)
    if task is None:
        task = ai_task_service.open_task(ctx.db, lead.id)
        if task is None:
            recent = ctx.db.scalar(
                select(LeadQualification)
                .where(
                    LeadQualification.lead_id == lead.id,
                    LeadQualification.created_at >= ctx.run.started_at - timedelta(minutes=10),
                )
                .order_by(LeadQualification.created_at.desc())
                .limit(1)
            )
            if recent is not None:  # the automatic qualification already finished
                return StepResult(output=_qualification_output(recent))
            task = ai_task_service.queue_qualification(ctx.db, lead, trigger="workflow")
        return _start_waiting(ctx, task_id=str(task.id))
    if task.status in DONE:
        q = ctx.db.scalar(select(LeadQualification).where(LeadQualification.ai_task_id == task.id))
        if q is not None:
            return StepResult(output=_qualification_output(q))
        return StepResult(output={"score": lead.score, "priority": lead.priority})
    if task.status == "failed":
        raise _failed(ctx, task, "qualify this lead")
    if _too_long(ctx):
        raise _timeout(ctx)
    return StepResult(wait=POLL)


# ---------------------------------------------------------------- sentiment


def analyze_sentiment(ctx: StepContext, config: NoConfig) -> StepResult:
    lead = ctx.require_lead()
    if ctx.test:
        return StepResult(output={"simulated": True, "would": "Read the newest customer email"})
    message_id = ctx.state.get("message_id") or ctx.run.trigger_payload.get("message_id")
    message = ctx.db.get(Message, uuid.UUID(str(message_id))) if message_id else None
    if message is None:
        message = ctx.db.scalar(
            select(Message)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(Conversation.lead_id == lead.id, Message.direction == "inbound")
            .order_by(Message.created_at.desc())
            .limit(1)
        )
    if message is None:
        return StepResult(output={"sentiment": None, "note": "No customer email to read yet"})
    ctx.state["message_id"] = str(message.id)
    if message.sentiment:
        return StepResult(
            output={
                "sentiment": message.sentiment,
                "confidence": float(message.sentiment_confidence or 0),
                "message_id": str(message.id),
            }
        )
    task = _task(ctx)
    if task is None:
        task = ai_task_service.queue_task(
            ctx.db,
            organization_id=lead.organization_id,
            task_type="sentiment",
            entity_type="message",
            entity_id=message.id,
            trigger="workflow",
        )
        return _start_waiting(ctx, task_id=str(task.id), message_id=str(message.id))
    if task.status in DONE:
        ctx.db.refresh(message)
        return StepResult(output={"sentiment": message.sentiment, "message_id": str(message.id)})
    if task.status == "failed":
        raise _failed(ctx, task, "read the customer's mood")
    if _too_long(ctx):
        raise _timeout(ctx)
    return StepResult(wait=POLL)


# ---------------------------------------------------------------- summary


def summarize_conversation(ctx: StepContext, config: NoConfig) -> StepResult:
    lead = ctx.require_lead()
    if ctx.test:
        return StepResult(output={"simulated": True, "would": "Summarise the email thread"})
    conversation = ctx.db.scalar(
        select(Conversation)
        .where(Conversation.lead_id == lead.id)
        .order_by(Conversation.last_message_at.desc())
        .limit(1)
    )
    if conversation is None:
        return StepResult(output={"summary": None, "note": "No conversation yet"})
    task = _task(ctx)
    if task is None:
        task = ai_task_service.queue_task(
            ctx.db,
            organization_id=lead.organization_id,
            task_type="summary",
            entity_type="conversation",
            entity_id=conversation.id,
            trigger="workflow",
        )
        return _start_waiting(ctx, task_id=str(task.id))
    if task.status in DONE:
        ctx.db.refresh(conversation)
        summary = conversation.summary or {}
        return StepResult(
            output={"summary": summary.get("overview"), "next_steps": summary.get("next_steps", [])}
        )
    if task.status == "failed":
        raise _failed(ctx, task, "summarise the conversation")
    if _too_long(ctx):
        raise _timeout(ctx)
    return StepResult(wait=POLL)


# ---------------------------------------------------------------- draft


def create_draft(ctx: StepContext, config: DraftConfig) -> StepResult:
    lead = ctx.require_lead()
    if ctx.test:
        return StepResult(
            output={"simulated": True, "would": "Write a reply draft (nothing is sent)"}
        )
    if not lead.email:
        raise StepError(
            "NO_EMAIL", "This lead has no email address. Add one on the lead page, then retry."
        )
    draft_id = ctx.state.get("draft_id")
    if not draft_id:
        conversation = inbox_service.conversation_for_lead(ctx.db, lead)
        busy = ctx.db.scalar(
            select(EmailDraft.id).where(
                EmailDraft.conversation_id == conversation.id,
                EmailDraft.status.in_(ACTIVE_DRAFT),
            )
        )
        if busy is not None:
            raise StepError(
                "DRAFT_IN_PROGRESS",
                "This lead already has a draft in progress. Finish or withdraw it in the Inbox, "
                "then retry this step.",
            )
        draft = EmailDraft(
            organization_id=lead.organization_id,
            conversation_id=conversation.id,
            lead_id=lead.id,
            source="ai",
            status="generating",
            instructions=config.instructions,
        )
        ctx.db.add(draft)
        ctx.db.flush()
        task = AITask(
            organization_id=lead.organization_id,
            type="draft",
            entity_type="email_draft",
            entity_id=draft.id,
            status="queued",
            trigger="workflow",
            queued_at=ctx.now,
        )
        ctx.db.add(task)
        ctx.db.flush()
        draft.ai_task_id = task.id
        task_id = str(task.id)
        run_after_commit(ctx.db, lambda: queue.enqueue_ai("ai.generate_draft", task_id))
        return _start_waiting(ctx, draft_id=str(draft.id), task_id=task_id)
    draft = ctx.db.get(EmailDraft, uuid.UUID(draft_id))
    if draft is None:
        ctx.state.clear()
        raise StepError("DRAFT_MISSING", "The draft was deleted.", retryable=True)
    if draft.status == "generating":
        if _too_long(ctx):
            draft.status = "failed"
            draft.error_message = "The AI didn't answer in time."
            raise _timeout(ctx)
        return StepResult(wait=POLL)
    if draft.status == "failed":
        message = draft.error_message or "unknown error"
        ctx.state.clear()
        raise StepError(
            "AI_DRAFT_FAILED", f"The AI couldn't write the draft: {message}", retryable=True
        )
    if draft.status in ("withdrawn", "rejected"):
        raise StepError("DRAFT_WITHDRAWN", f"The draft was {draft.status} in the Inbox.")
    return StepResult(
        output={
            "draft_id": str(draft.id),
            "conversation_id": str(draft.conversation_id),
            "subject": draft.subject,
        }
    )


def _ai(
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
            kind="ai",
            label=label,
            description=description,
            group="AI",
            config_model=model,
            fields=fields,
            handler=fn,
        )
    )


_ai(
    "ai.qualify_lead",
    "Qualify lead (AI)",
    "Reads the inquiry, fills budget / city / timeline and scores the lead.",
    qualify_lead,
    NoConfig,
)
_ai(
    "ai.analyze_sentiment",
    "Analyse sentiment (AI)",
    "Positive, neutral or negative, for the newest customer email.",
    analyze_sentiment,
    NoConfig,
)
_ai(
    "ai.summarize_conversation",
    "Summarise conversation (AI)",
    "A short overview and next steps of the email thread.",
    summarize_conversation,
    NoConfig,
)
_ai(
    "ai.create_draft",
    "Write reply draft (AI)",
    "Writes an email reply. Nothing is sent: an approval step must come next.",
    create_draft,
    DraftConfig,
    (
        FieldSpec(
            "instructions",
            "Extra instructions",
            "textarea",
            help="Optional, e.g. “Offer a site visit this weekend”. Max 500 characters.",
        ),
    ),
)
