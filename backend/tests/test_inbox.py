"""Inbox, AI drafts, approval and sending (Phase 6), with fake models and a memory mailbox."""

import json
import smtplib
import uuid
from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.ai.client import AIUnavailableError, Message, ProviderResult, ProviderStatus
from app.ai.inbox_tasks import process_draft_task, process_sentiment_task, process_summary_task
from app.core.database import SessionLocal
from app.core.tenancy import system_context
from app.integrations.email.message import EmailMessage
from app.models import AITask, OutboundEmail
from app.services import ai_task_service, email_service
from app.services.draft_service import deliver_outbound
from tests.helpers import invite_and_join, signup

FORM = "/api/v1/public/forms/skyline-realty"
DRAFT = {
    "subject": "Two-bedroom apartments in Lahore",
    "body": "Dear Ahmed,\n\nThank you for contacting Skyline Realty. Would a visit this week "
    "suit you?\n\nKind regards,\nAli Raza",
    "tone_used": "professional",
    "assumptions": [],
    "needs_info": ["Preferred area"],
}


class Fake:
    name = "fake"

    def __init__(self, *answers: Any) -> None:
        self.answers = list(answers)
        self.calls: list[list[Message]] = []

    def generate_structured(
        self, messages: list[Message], schema: dict[str, Any], **_: Any
    ) -> ProviderResult:
        self.calls.append(messages)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return ProviderResult(answer, json.dumps(answer), 900, "fake-model", "fake")

    def status(self) -> ProviderStatus:
        return ProviderStatus(available=True, provider="fake")


class FailingSender:
    name = "failing"

    def send(self, message: EmailMessage) -> None:
        raise smtplib.SMTPServerDisconnected("down")


def inquiry(
    make_client: Callable[[], TestClient], message: str, email: str = "ahmed@example.com"
) -> None:
    visitor = make_client()
    visitor.headers.pop("X-CSRF-Token", None)
    visitor.headers["X-Forwarded-For"] = f"198.51.100.{uuid.uuid4().int % 200 + 1}"
    response = visitor.post(
        f"{FORM}/inquiries",
        json={
            "submission_id": str(uuid.uuid4()),
            "full_name": "Ahmed Khan",
            "email": email,
            "phone": "+92 300 1234567",
            "interest": "Buy an apartment",
            "message": message,
            "consent": True,
        },
    )
    assert response.status_code == 201, response.text


def conversation(client: TestClient, **params: Any) -> dict[str, Any]:
    page = client.get("/api/v1/conversations", params=params).json()
    assert page["items"], page
    return page["items"][0]  # type: ignore[no-any-return]


def open_task(task_type: str) -> AITask:
    with SessionLocal() as db, system_context(db):
        task = db.scalar(select(AITask).where(AITask.type == task_type, AITask.status == "queued"))
        assert task is not None
        return task


def outbound_rows() -> list[OutboundEmail]:
    with SessionLocal() as db, system_context(db):
        return list(db.scalars(select(OutboundEmail)))


def customer_emails() -> list[EmailMessage]:
    return [m for m in email_service.MEMORY_OUTBOX if m.kind == "customer_reply"]


def make_draft(owner: TestClient, conv_id: str) -> dict[str, Any]:
    started = owner.post(f"/api/v1/conversations/{conv_id}/drafts", json={})
    assert started.status_code == 202, started.text
    assert started.json()["status"] == "generating"
    assert process_draft_task(open_task("draft").id, provider=Fake(DRAFT)) == "succeeded"
    draft = owner.get(f"/api/v1/conversations/{conv_id}").json()["active_draft"]
    assert draft["status"] == "draft"
    return draft  # type: ignore[no-any-return]


def test_inquiries_become_one_conversation(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    inquiry(make_client, "I want a 2-bed flat in Lahore.")
    inquiry(make_client, "Also, is parking included?")
    page = owner.get("/api/v1/conversations").json()
    assert page["total"] == 1
    conv = page["items"][0]
    assert conv["unread_count"] == 2
    assert conv["needs_response"] is True
    assert page["counts"]["unread"] == 1
    messages = owner.get(f"/api/v1/conversations/{conv['id']}/messages").json()
    assert [m["direction"] for m in messages] == ["inbound", "inbound"]

    owner.post(f"/api/v1/conversations/{conv['id']}/read")
    assert conversation(owner)["unread_count"] == 0
    assert owner.get("/api/v1/conversations", params={"q": "parking"}).json()["total"] == 1

    note = owner.post(f"/api/v1/conversations/{conv['id']}/notes", json={"body": "Call him"})
    assert note.status_code == 201
    assert note.json()[-1]["direction"] == "internal_note"
    assert customer_emails() == []  # notes are never emailed


def test_draft_needs_approval_then_sends_once(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    agent = make_client()
    joined = invite_and_join(owner, agent, "bilal@skylinerealty.pk", "sales_agent", "Bilal")
    inquiry(make_client, "I want a 2-bed flat in Lahore.")
    conv = conversation(owner)
    owner.patch(
        f"/api/v1/leads/{conv['lead']['id']}", json={"owner_membership_id": joined["membership_id"]}
    )

    # The agent drafts and submits; the agent cannot approve.
    draft = make_draft(agent, conv["id"])
    # Agents may not approve at all: refused before the draft's state is even checked.
    assert agent.post(f"/api/v1/drafts/{draft['id']}/approve", json={}).status_code == 403
    sent_directly = agent.post(f"/api/v1/drafts/{draft['id']}/send")
    assert sent_directly.status_code == 409
    assert sent_directly.json()["error"]["code"] == "APPROVAL_REQUIRED"
    assert agent.post(f"/api/v1/drafts/{draft['id']}/submit").json()["status"] == "submitted"
    denied = agent.post(f"/api/v1/drafts/{draft['id']}/approve", json={})
    assert denied.status_code == 403
    assert outbound_rows() == []

    # The owner approves → queued → the worker sends it.
    approved = owner.post(f"/api/v1/drafts/{draft['id']}/approve", json={"comment": "Good"})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "sending"
    [row] = outbound_rows()
    assert deliver_outbound(row.id) == "sent"
    assert deliver_outbound(row.id) == "sent"  # run twice …
    assert len(customer_emails()) == 1  # … one email
    email = customer_emails()[0]
    assert email.to == "ahmed@example.com"
    assert email.headers["Message-ID"] == row.message_id

    detail = owner.get(f"/api/v1/conversations/{conv['id']}").json()
    assert detail["active_draft"] is None
    assert detail["needs_response"] is False
    messages = owner.get(f"/api/v1/conversations/{conv['id']}/messages").json()
    assert messages[-1]["direction"] == "outbound"
    assert messages[-1]["delivery_status"] == "sent"
    activities = owner.get(f"/api/v1/leads/{conv['lead']['id']}/activities").json()
    assert any(a["summary"].startswith("Email sent:") for a in activities)


def test_worker_refuses_unapproved_email(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    inquiry(make_client, "Hello")
    conv = conversation(owner)
    draft = make_draft(owner, conv["id"])
    owner.post(f"/api/v1/drafts/{draft['id']}/submit")
    owner.post(f"/api/v1/drafts/{draft['id']}/approve", json={})
    [row] = outbound_rows()
    # Someone tampers: the draft text changes after approval (new version, no approval).
    with SessionLocal() as db, system_context(db):
        from app.models import EmailDraft

        stored = db.get(EmailDraft, uuid.UUID(draft["id"]))
        assert stored is not None
        stored.version += 1
        db.commit()
    assert deliver_outbound(row.id) == "failed"
    assert customer_emails() == []


def test_rejected_draft_can_be_fixed_and_resubmitted(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    inquiry(make_client, "Hello")
    conv = conversation(owner)
    draft = make_draft(owner, conv["id"])
    owner.post(f"/api/v1/drafts/{draft['id']}/submit")
    rejected = owner.post(f"/api/v1/drafts/{draft['id']}/reject", json={"comment": "Add price"})
    assert rejected.json()["status"] == "rejected"
    stale = owner.patch(f"/api/v1/drafts/{draft['id']}", json={"version": 0, "body": "x"})
    assert stale.status_code == 409
    edited = owner.patch(
        f"/api/v1/drafts/{draft['id']}",
        json={"version": rejected.json()["version"], "body": "Updated text with prices"},
    )
    assert edited.json()["status"] == "draft"
    assert edited.json()["edited"] is True
    assert owner.post(f"/api/v1/drafts/{draft['id']}/submit").json()["status"] == "submitted"


def test_approval_off_allows_direct_send(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    owner.patch("/api/v1/ai-agent/config", json={"require_email_approval": False})
    inquiry(make_client, "Hello")
    conv = conversation(owner)
    manual = owner.post(
        f"/api/v1/conversations/{conv['id']}/drafts/manual",
        json={"subject": "Hi Ahmed", "body": "Thanks, we'll call you today."},
    )
    assert manual.status_code == 201, manual.text
    sent = owner.post(f"/api/v1/drafts/{manual.json()['id']}/send")
    assert sent.status_code == 200, sent.text
    assert sent.json()["approvals"][0]["decision"] == "not_required"
    assert deliver_outbound(outbound_rows()[0].id) == "sent"
    assert len(customer_emails()) == 1


def test_one_draft_at_a_time_and_withdraw(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    inquiry(make_client, "Hello")
    conv = conversation(owner)
    first = owner.post(f"/api/v1/conversations/{conv['id']}/drafts", json={}).json()
    again = owner.post(f"/api/v1/conversations/{conv['id']}/drafts", json={})
    assert again.status_code == 409
    assert owner.post(f"/api/v1/drafts/{first['id']}/withdraw").json()["status"] == "withdrawn"
    # The AI finishes after Cancel: its answer is thrown away.
    assert process_draft_task(open_task("draft").id, provider=Fake(DRAFT)) == "succeeded"
    assert owner.get(f"/api/v1/conversations/{conv['id']}").json()["active_draft"] is None


def test_ai_failure_lets_you_write_manually(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    inquiry(make_client, "Hello")
    conv = conversation(owner)
    owner.post(f"/api/v1/conversations/{conv['id']}/drafts", json={})
    task = open_task("draft")
    down = Fake(AIUnavailableError("Can't reach Ollama."))
    assert process_draft_task(task.id, provider=down) == "retry"
    assert process_draft_task(task.id, provider=down) == "retry"
    assert process_draft_task(task.id, provider=down) == "failed"
    draft = owner.get(f"/api/v1/conversations/{conv['id']}").json()["active_draft"]
    assert draft["status"] == "failed"
    assert "Ollama" in draft["error_message"]
    manual = owner.post(
        f"/api/v1/conversations/{conv['id']}/drafts/manual",
        json={"subject": "Hi", "body": "Thanks!"},
    )
    assert manual.status_code == 201


def test_refine_makes_a_new_version(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    inquiry(make_client, "Hello")
    conv = conversation(owner)
    draft = make_draft(owner, conv["id"])
    refined = owner.post(f"/api/v1/drafts/{draft['id']}/refine", json={"action": "shorter"})
    assert refined.status_code == 202
    model = Fake({**DRAFT, "body": "Short reply.\n\nAli"})
    assert process_draft_task(open_task("draft").id, provider=model) == "succeeded"
    prompt = model.calls[0][1].content
    assert "Make the reply noticeably shorter" in prompt
    assert DRAFT["body"].splitlines()[0] in prompt  # the previous draft is the starting point
    updated = owner.get(f"/api/v1/conversations/{conv['id']}").json()["active_draft"]
    assert updated["body"].startswith("Short reply")
    assert updated["version"] == draft["version"] + 1


def test_send_failure_retries_then_fails_and_can_retry(
    make_client: Callable[[], TestClient],
) -> None:
    owner = make_client()
    signup(owner)
    inquiry(make_client, "Hello")
    conv = conversation(owner)
    draft = make_draft(owner, conv["id"])
    owner.post(f"/api/v1/drafts/{draft['id']}/submit")
    owner.post(f"/api/v1/drafts/{draft['id']}/approve", json={})
    [row] = outbound_rows()
    assert deliver_outbound(row.id, sender=FailingSender()) == "retry"
    assert deliver_outbound(row.id, sender=FailingSender()) == "retry"
    assert deliver_outbound(row.id, sender=FailingSender()) == "failed"
    failed = owner.get(f"/api/v1/conversations/{conv['id']}").json()["active_draft"]
    assert failed["status"] == "failed"
    retried = owner.post(f"/api/v1/drafts/{draft['id']}/retry-send")
    assert retried.json()["status"] == "sending"
    assert deliver_outbound(row.id) == "sent"
    assert len(customer_emails()) == 1


def test_customer_reply_threads_and_gets_sentiment(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    inquiry(make_client, "Hello")
    conv = conversation(owner)
    draft = make_draft(owner, conv["id"])
    owner.post(f"/api/v1/drafts/{draft['id']}/submit")
    owner.post(f"/api/v1/drafts/{draft['id']}/approve", json={})
    row = outbound_rows()[0]
    deliver_outbound(row.id)

    reply = owner.post(
        "/api/v1/dev/inbound-email",
        json={
            "from_email": "ahmed@example.com",
            "subject": "Re: Two-bedroom apartments",
            "body": "Thank you! Saturday works great for a visit.",
            "in_reply_to": row.message_id,
        },
    )
    assert reply.status_code == 201, reply.text
    assert reply.json()["conversation_id"] == conv["id"]
    unknown = owner.post(
        "/api/v1/dev/inbound-email",
        json={"from_email": "nobody@example.com", "body": "Hi"},
    )
    assert unknown.status_code == 404

    with SessionLocal() as db:
        ai_task_service.dispatch_events(db)
    with SessionLocal() as db, system_context(db):
        task = db.scalar(
            select(AITask).where(
                AITask.type == "sentiment",
                AITask.entity_id == uuid.UUID(reply.json()["message_id"]),
            )
        )
    assert task is not None
    happy = {"label": "Positive", "confidence": 0.9, "reason": "keen to visit"}
    assert process_sentiment_task(task.id, provider=Fake(happy)) == "succeeded"
    detail = owner.get(f"/api/v1/conversations/{conv['id']}").json()
    assert detail["sentiment_latest"] == "positive"
    assert detail["needs_response"] is True
    last = owner.get(f"/api/v1/conversations/{conv['id']}/messages").json()[-1]
    assert last["sentiment"] == "positive"


def test_summary(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    inquiry(make_client, "I want a 2-bed flat in Lahore, 2 crore.")
    conv = conversation(owner)
    queued = owner.post(f"/api/v1/conversations/{conv['id']}/summarize")
    assert queued.status_code == 202
    summary = {
        "overview": "Ahmed wants a 2-bed flat in Lahore.",
        "requirements": ["2-bed flat", "Lahore", "PKR 2 crore"],
        "decisions": [],
        "outstanding_questions": ["Preferred area"],
        "commitments": [],
        "next_steps": ["Share listings"],
    }
    assert process_summary_task(queued.json()["task_id"], provider=Fake(summary)) == "succeeded"
    detail = owner.get(f"/api/v1/conversations/{conv['id']}").json()
    assert detail["summary"]["requirements"] == ["2-bed flat", "Lahore", "PKR 2 crore"]
    assert detail["summary_updated_at"] is not None


def test_agents_only_see_their_conversations_and_orgs_are_separate(
    make_client: Callable[[], TestClient],
) -> None:
    owner = make_client()
    signup(owner)
    agent = make_client()
    invite_and_join(owner, agent, "bilal@skylinerealty.pk", "sales_agent", "Bilal")
    inquiry(make_client, "Hello")
    conv = conversation(owner)
    assert agent.get("/api/v1/conversations").json()["total"] == 0
    assert agent.get(f"/api/v1/conversations/{conv['id']}").status_code == 404
    assert (
        agent.post(
            "/api/v1/dev/inbound-email", json={"from_email": "a@b.co", "body": "x"}
        ).status_code
        == 403
    )

    other = make_client()
    signup(other, email="omar@brightline.pk", organization="Brightline Marketing")
    assert other.get(f"/api/v1/conversations/{conv['id']}").status_code == 404
    assert other.get("/api/v1/conversations").json()["total"] == 0
    with SessionLocal() as db, system_context(db):
        assert db.scalar(select(func.count()).select_from(OutboundEmail)) == 0


def test_mailpit_test_email(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    result = owner.post("/api/v1/integrations/email/test").json()
    assert result["ok"] is True
    assert email_service.MEMORY_OUTBOX[-1].kind == "test"
