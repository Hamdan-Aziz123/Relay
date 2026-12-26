"""Workflow engine end to end (Phase 8), with fake AI models and a memory mailbox.

There is no Celery worker in tests: `advance()` runs the steps that are due, the
way the worker and Celery Beat would, optionally pretending time has passed.
"""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.ai.inbox_tasks import process_draft_task
from app.ai.qualification import process_qualification_task
from app.core.database import SessionLocal
from app.core.tenancy import system_context
from app.models import AITask, EmailDraft, Event, Lead, Note, OutboundEmail, Workflow, WorkflowRun
from app.services import ai_task_service
from app.services.draft_service import deliver_outbound
from app.workflows import engine
from tests.helpers import invite_and_join, signup
from tests.test_ai_qualification import GOOD, FakeModel
from tests.test_inbox import DRAFT, Fake, customer_emails, inquiry

API = "/api/v1"


# ---------------------------------------------------------------- helpers


def dispatch() -> None:
    with SessionLocal() as db:
        ai_task_service.dispatch_events(db)


def advance(minutes: float = 0) -> None:
    moment = datetime.now(UTC) + timedelta(minutes=minutes)
    with SessionLocal() as db, system_context(db):
        engine.run_due_inline(db, now=moment)


def queued(task_type: str) -> AITask:
    with SessionLocal() as db, system_context(db):
        task = db.scalar(select(AITask).where(AITask.type == task_type, AITask.status == "queued"))
        assert task is not None, f"no queued {task_type} task"
        return task


def outbound_rows() -> list[OutboundEmail]:
    with SessionLocal() as db, system_context(db):
        return list(db.scalars(select(OutboundEmail)))


def count(model: Any) -> int:
    with SessionLocal() as db, system_context(db):
        return db.scalar(select(func.count()).select_from(model)) or 0


def node(node_id: str, node_type: str, config: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"id": node_id, "type": node_type, "config": config or {}, "position": {"x": 0, "y": 0}}


def edge(source: str, target: str, handle: str = "out") -> dict[str, Any]:
    return {
        "id": f"{source}-{handle}-{target}",
        "source": source,
        "target": target,
        "handle": handle,
    }


def build(
    client: TestClient,
    *,
    template: str | None = None,
    nodes: list[dict[str, Any]] | None = None,
    edges: list[dict[str, Any]] | None = None,
    activate: bool = True,
) -> dict[str, Any]:
    created = client.post(f"{API}/workflows", json={"template_key": template} if template else {})
    assert created.status_code == 201, created.text
    workflow = created.json()
    if nodes is not None:
        saved = client.patch(
            f"{API}/workflows/{workflow['id']}",
            json={
                "revision": workflow["revision"],
                "definition": {"nodes": nodes, "edges": edges or []},
            },
        )
        assert saved.status_code == 200, saved.text
        workflow = saved.json()
    if activate:
        active = client.post(f"{API}/workflows/{workflow['id']}/activate")
        assert active.status_code == 200, active.text
        workflow = active.json()
    return workflow


def runs(client: TestClient, **params: Any) -> list[dict[str, Any]]:
    page = client.get(f"{API}/workflow-runs", params=params)
    assert page.status_code == 200, page.text
    return page.json()["items"]  # type: ignore[no-any-return]


def run_detail(client: TestClient, run_id: str) -> dict[str, Any]:
    response = client.get(f"{API}/workflow-runs/{run_id}")
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def step(detail: dict[str, Any], node_type: str) -> dict[str, Any]:
    return next(s for s in detail["steps"] if s["node_type"] == node_type)


def manual_lead(client: TestClient, name: str, email: str, **extra: Any) -> dict[str, Any]:
    response = client.post(f"{API}/leads", json={"first_name": name, "email": email, **extra})
    assert response.status_code == 201, response.text
    return response.json()["lead"]  # type: ignore[no-any-return]


def lahore_inquiry_until_approval(make_client: Callable[[], TestClient], owner: TestClient) -> str:
    """Form inquiry → qualify (fake AI) → score ≥ 60 → AI draft → waiting for approval."""
    build(owner, template="qualify_and_draft")
    inquiry(make_client, "I want to buy a 2-bedroom apartment in Lahore, budget 2 crore.")
    dispatch()
    [run] = runs(owner)
    advance()  # qualify step reuses the automatic qualification job and waits
    assert (
        process_qualification_task(queued("qualification").id, provider=FakeModel(GOOD))
        == "succeeded"
    )
    advance(1)  # qualify done → condition yes → draft queued
    assert process_draft_task(queued("draft").id, provider=Fake(DRAFT)) == "succeeded"
    advance(2)  # draft ready → approval: submitted, waiting
    detail = run_detail(owner, run["id"])
    assert detail["status"] == "waiting_for_approval"
    return run["id"]  # type: ignore[no-any-return]


# ---------------------------------------------------------------- builder rules


def test_builder_validation_versions_and_permissions(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    manager = make_client()
    invite_and_join(owner, manager, "sara@skylinerealty.pk", "sales_manager", "Sara")
    agent = make_client()
    invite_and_join(owner, agent, "bilal@skylinerealty.pk", "sales_agent", "Bilal")

    blank = owner.post(f"{API}/workflows", json={"name": "Lahore follow-up"}).json()
    assert blank["status"] == "draft"
    assert any("Add a trigger" in i["message"] for i in blank["issues"])
    refused = owner.post(f"{API}/workflows/{blank['id']}/activate")
    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "WORKFLOW_INVALID"

    nodes = [
        node("t", "trigger.lead_created"),
        node("n", "action.add_note", {"body": "Hi {{lead.name}}"}),
    ]
    saved = owner.patch(
        f"{API}/workflows/{blank['id']}",
        json={
            "revision": blank["revision"],
            "definition": {"nodes": nodes, "edges": [edge("t", "n")]},
        },
    )
    assert saved.status_code == 200, saved.text
    assert [i for i in saved.json()["issues"] if i["severity"] == "error"] == []
    stale = owner.patch(
        f"{API}/workflows/{blank['id']}", json={"revision": blank["revision"], "name": "X"}
    )
    assert stale.status_code == 409

    v1 = owner.post(f"{API}/workflows/{blank['id']}/activate").json()
    assert (v1["status"], v1["version"], v1["has_unpublished_changes"]) == ("active", 1, False)
    nodes[1]["config"]["body"] = "Changed"
    edited = owner.patch(
        f"{API}/workflows/{blank['id']}",
        json={
            "revision": v1["revision"],
            "definition": {"nodes": nodes, "edges": [edge("t", "n")]},
        },
    ).json()
    assert edited["has_unpublished_changes"] is True
    assert edited["version"] == 1  # still running v1 until activated again
    v2 = owner.post(f"{API}/workflows/{blank['id']}/activate").json()
    assert v2["version"] == 2
    assert [v["version"] for v in v2["versions"]] == [2, 1]

    assert owner.delete(f"{API}/workflows/{blank['id']}").status_code == 409  # active
    copy = owner.post(f"{API}/workflows/{blank['id']}/duplicate").json()
    assert copy["status"] == "draft"
    assert copy["name"] == "Copy of Lahore follow-up"
    assert owner.post(f"{API}/workflows/{blank['id']}/deactivate").json()["status"] == "paused"
    assert owner.delete(f"{API}/workflows/{blank['id']}").status_code == 204

    assert manager.get(f"{API}/workflows").status_code == 200
    assert manager.post(f"{API}/workflows", json={}).status_code == 403
    assert agent.get(f"{API}/workflows").status_code == 403
    types = owner.get(f"{API}/workflows/node-types").json()
    assert {"trigger.lead_created", "condition.check", "flow.approval"} <= {t["key"] for t in types}


# ---------------------------------------------------------------- the main journey


def test_qualify_draft_approve_send_exactly_once(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    run_id = lahore_inquiry_until_approval(make_client, owner)
    detail = run_detail(owner, run_id)
    approval = step(detail, "flow.approval")
    assert approval["can_decide"] is True
    assert outbound_rows() == []  # nothing leaves before a human says yes

    decided = owner.post(
        f"{API}/workflow-runs/{run_id}/steps/{approval['id']}/decision",
        json={"decision": "approved", "comment": "Looks good"},
    )
    assert decided.status_code == 200, decided.text
    [row] = outbound_rows()
    assert deliver_outbound(row.id) == "sent"
    advance(1)
    advance(1)  # running twice changes nothing
    detail = run_detail(owner, run_id)
    assert detail["status"] == "completed"
    send = step(detail, "action.send_email")
    assert send["output"]["idempotency_key"] == row.idempotency_key
    assert len(customer_emails()) == 1
    assert step(detail, "condition.check")["output_handle"] == "yes"


def test_email_outage_fails_then_retry_sends_once(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    manager = make_client()
    invite_and_join(owner, manager, "sara@skylinerealty.pk", "sales_manager", "Sara")
    run_id = lahore_inquiry_until_approval(make_client, owner)

    flags = owner.patch(f"{API}/integrations/dev-flags", json={"simulate_email_outage": True})
    assert flags.json() == {"available": True, "simulate_email_outage": True}
    approval = step(run_detail(owner, run_id), "flow.approval")
    manager.post(
        f"{API}/workflow-runs/{run_id}/steps/{approval['id']}/decision",
        json={"decision": "approved"},
    )
    [row] = outbound_rows()
    assert [deliver_outbound(row.id) for _ in range(3)] == ["retry", "retry", "failed"]
    advance(1)

    failed = run_detail(owner, run_id)
    assert failed["status"] == "failed"
    send = step(failed, "action.send_email")
    assert (send["status"], send["error_code"]) == ("failed", "EMAIL_PROVIDER_TIMEOUT")
    assert (send["attempt"], send["max_attempts"]) == (3, 3)
    assert send["error_help"]
    assert send["technical_details"]  # the owner sees technical details …
    assert (
        step(run_detail(manager, run_id), "action.send_email")["technical_details"] is None
    )  # … a manager doesn't
    assert failed["can_retry"] is True
    assert customer_emails() == []

    owner.patch(f"{API}/integrations/dev-flags", json={"simulate_email_outage": False})
    retried = manager.post(f"{API}/workflow-runs/{run_id}/retry")
    assert retried.status_code == 200, retried.text
    assert deliver_outbound(row.id) == "sent"
    advance(1)
    done = run_detail(owner, run_id)
    assert done["status"] == "completed"
    assert len(step(done, "action.send_email")["attempt_log"]) >= 1  # history is kept
    assert len(customer_emails()) == 1  # the same email row, sent once
    assert len(outbound_rows()) == 1
    assert manager.post(f"{API}/workflow-runs/{run_id}/retry").status_code == 409


# ---------------------------------------------------------------- engine behaviour


def test_retries_back_off_then_fail_and_retry_continues(
    make_client: Callable[[], TestClient],
) -> None:
    owner = make_client()
    signup(owner)
    build(
        owner,
        nodes=[
            node("t", "trigger.lead_created"),
            node("f", "dev.demo_fail", {"mode": "succeed_on_third"}),
            node("n", "action.add_note", {"body": "after the demo"}),
        ],
        edges=[edge("t", "f"), edge("f", "n")],
    )
    manual_lead(owner, "Hina", "hina@example.com")
    dispatch()
    [run] = runs(owner)
    advance()
    fail = step(run_detail(owner, run["id"]), "dev.demo_fail")
    assert (fail["status"], fail["attempt"], fail["error_code"]) == ("pending", 1, "DEMO_FAILURE")
    advance(0.1)  # backoff not over: nothing happens
    assert step(run_detail(owner, run["id"]), "dev.demo_fail")["attempt"] == 1
    advance(1)  # after 30 s → attempt 2
    advance(5)  # after 2 min → attempt 3 succeeds
    detail = run_detail(owner, run["id"])
    assert detail["status"] == "completed"
    assert step(detail, "dev.demo_fail")["attempt"] == 3
    assert len(step(detail, "dev.demo_fail")["attempt_log"]) == 2
    assert count(Note) == 1


def test_missing_branch_and_version_pinning(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    rules = {"rules": [{"field": "budget", "operator": "gte", "value": 10_000_000}]}
    nodes = [
        node("t", "trigger.lead_created"),
        node("w", "flow.delay", {"amount": 1, "unit": "hours"}),
        node("c", "condition.check", rules),
        node("yes", "action.add_note", {"body": "big budget"}),
        node("no", "action.add_note", {"body": "small budget"}),
        node("missing", "action.add_note", {"body": "v1: ask for the budget"}),
    ]
    edges = [
        edge("t", "w"),
        edge("w", "c"),
        edge("c", "yes", "yes"),
        edge("c", "no", "no"),
        edge("c", "missing", "missing"),
    ]
    workflow = build(owner, nodes=nodes, edges=edges)
    lead = manual_lead(owner, "Imran", "imran@example.com")
    dispatch()
    advance()  # the run waits one hour

    nodes[5]["config"]["body"] = "v2: ask for the budget"
    current = owner.get(f"{API}/workflows/{workflow['id']}").json()
    owner.patch(
        f"{API}/workflows/{workflow['id']}",
        json={"revision": current["revision"], "definition": {"nodes": nodes, "edges": edges}},
    )
    assert owner.post(f"{API}/workflows/{workflow['id']}/activate").json()["version"] == 2

    advance(61)
    [run] = runs(owner)
    detail = run_detail(owner, run["id"])
    assert detail["version_number"] == 1
    assert step(detail, "condition.check")["output_handle"] == "missing"
    notes = owner.get(f"{API}/leads/{lead['id']}/notes").json()
    assert [n["body"] for n in notes] == ["🤖 v1: ask for the budget"]  # the pinned version ran


def test_events_start_each_workflow_once_and_never_loop(
    make_client: Callable[[], TestClient],
) -> None:
    owner = make_client()
    signup(owner)
    build(
        owner,
        nodes=[
            node("t", "trigger.priority_changed"),
            node("p", "action.set_priority", {"priority": "low"}),
        ],
        edges=[edge("t", "p")],
    )
    lead = manual_lead(owner, "Zara", "zara@example.com")
    owner.patch(f"{API}/leads/{lead['id']}", json={"priority": "high"})
    dispatch()
    advance()
    dispatch()  # the step's own priority change is an event too …
    advance()
    assert len(runs(owner)) == 1  # … but it never restarts the same workflow
    with SessionLocal() as db, system_context(db):
        event = db.scalar(
            select(Event).where(Event.type == "lead.priority_changed").order_by(Event.created_at)
        )
        assert event is not None
        assert engine.on_event(db, event) == 0  # replaying the same event starts nothing
        db.commit()
        stored = db.get(Lead, uuid.UUID(lead["id"]))
        assert stored is not None and stored.priority == "low"


def test_generic_approval_reject_and_cancel(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    agent = make_client()
    invite_and_join(owner, agent, "bilal@skylinerealty.pk", "sales_agent", "Bilal")
    build(
        owner,
        nodes=[
            node("t", "trigger.lead_created"),
            node("a", "flow.approval", {"approver_role": "admin"}),
            node("ok", "action.add_note", {"body": "approved"}),
            node("no", "action.add_note", {"body": "rejected"}),
        ],
        edges=[edge("t", "a"), edge("a", "ok", "approved"), edge("a", "no", "rejected")],
    )
    first = manual_lead(owner, "Omar", "omar@example.com")
    manual_lead(owner, "Sana", "sana@example.com")
    dispatch()
    advance()
    by_lead = {r["lead"]["id"]: r for r in runs(owner)}
    run_one = run_detail(owner, by_lead[first["id"]]["id"])
    assert run_one["status"] == "waiting_for_approval"
    approval = step(run_one, "flow.approval")
    rejected = owner.post(
        f"{API}/workflow-runs/{run_one['id']}/steps/{approval['id']}/decision",
        json={"decision": "rejected", "comment": "Not a fit"},
    )
    assert rejected.json()["status"] == "completed"
    assert step(rejected.json(), "flow.approval")["output_handle"] == "rejected"

    other = next(r for r in runs(owner) if r["lead"]["id"] != first["id"])
    cancelled = owner.post(f"{API}/workflow-runs/{other['id']}/cancel")
    assert cancelled.json()["status"] == "cancelled"
    assert all(s["status"] in ("completed", "cancelled") for s in cancelled.json()["steps"])
    advance(60 * 25)
    assert run_detail(owner, other["id"])["status"] == "cancelled"
    assert count(Note) == 1


def test_round_robin_takes_turns(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    a = invite_and_join(owner, make_client(), "a@skylinerealty.pk", "sales_agent", "Agent A")
    b = invite_and_join(owner, make_client(), "b@skylinerealty.pk", "sales_agent", "Agent B")
    group = owner.post(
        f"{API}/assignment-groups",
        json={"name": "Lahore team", "member_ids": [a["membership_id"], b["membership_id"]]},
    )
    assert group.status_code == 201, group.text
    build(
        owner,
        nodes=[
            node("t", "trigger.lead_created"),
            node(
                "as", "action.assign_lead", {"mode": "round_robin", "group_id": group.json()["id"]}
            ),
        ],
        edges=[edge("t", "as")],
    )
    for i in range(3):
        manual_lead(owner, f"Lead{i}", f"lead{i}@example.com")
        dispatch()
        advance()
    owners = [r["owner"]["full_name"] for r in owner.get(f"{API}/leads").json()["items"]]
    assert sorted(owners) == ["Agent A", "Agent A", "Agent B"]


def test_schedule_starts_one_run_per_slot(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    workflow = build(
        owner,
        nodes=[
            node(
                "t",
                "trigger.schedule",
                {"frequency": "daily", "time": "09:00", "min_days_since_contact": 3},
            ),
            node(
                "n", "action.notify", {"recipient": "managers", "title": "Follow up {{lead.name}}"}
            ),
        ],
        edges=[edge("t", "n")],
    )
    lead = manual_lead(owner, "Old", "old@example.com")
    with SessionLocal() as db, system_context(db):
        stored = db.get(Lead, uuid.UUID(lead["id"]))
        assert stored is not None
        stored.created_at = datetime(2027, 1, 1, tzinfo=UTC)
        wf = db.get(Workflow, uuid.UUID(workflow["id"]))
        assert wf is not None
        wf.activated_at = datetime(2027, 1, 2, tzinfo=UTC)
        db.commit()
        nine_oh_five_karachi = datetime(2027, 1, 10, 4, 5, tzinfo=UTC)
        assert engine.run_schedules(db, now=nine_oh_five_karachi) == 1
        assert engine.run_schedules(db, now=nine_oh_five_karachi + timedelta(minutes=1)) == 0
        assert engine.run_schedules(db, now=datetime(2027, 1, 10, 3, 0, tzinfo=UTC)) == 0


def test_test_run_is_dry(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    workflow = build(owner, template="qualify_and_draft", activate=False)
    lead = manual_lead(owner, "Test", "test@example.com", budget="2 crore")
    result = owner.post(f"{API}/workflows/{workflow['id']}/test", json={"lead_id": lead["id"]})
    assert result.status_code == 200, result.text
    detail = result.json()
    assert detail["is_test"] is True
    assert detail["status"] == "completed"
    qualify = step(detail, "ai.qualify_lead")
    assert qualify["output"]["simulated"] is True
    assert count(EmailDraft) == 0
    assert count(Note) == 0
    assert runs(owner) == []  # test runs are hidden from the normal list
    assert len(runs(owner, include_tests=True)) == 1


def test_other_organizations_see_nothing(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    workflow = build(
        owner,
        nodes=[node("t", "trigger.lead_created"), node("n", "action.add_note")],
        edges=[edge("t", "n")],
    )
    manual_lead(owner, "Ali", "ali.k@example.com")
    dispatch()
    advance()
    [run] = runs(owner)
    stranger = make_client()
    signup(stranger, email="ceo@otherco.pk", organization="Other Co")
    assert stranger.get(f"{API}/workflows/{workflow['id']}").status_code == 404
    assert stranger.get(f"{API}/workflow-runs/{run['id']}").status_code == 404
    assert stranger.get(f"{API}/workflows").json() == []
    assert count(WorkflowRun) == 1
