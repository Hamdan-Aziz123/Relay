"""Phase 10: CSV import, next actions, ⌘K search, page settings, admin sessions, auto summary."""

import uuid
from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.core.tenancy import system_context
from app.models import AITask, Lead, LeadImport, Notification, WorkflowRun
from app.services import ai_task_service
from tests.helpers import invite_and_join, signup
from tests.test_inbox import inquiry

API = "/api/v1"
CSV_HEADERS = {"Content-Type": "text/csv", "X-Filename": "expo-visitors.csv"}

FILE = (
    "Name,Email,Mobile,City,Priority\n"
    "Ayesha Khan,AYESHA@example.com,,Lahore,\n"  # line 2: already a lead (email)
    "Bilal Ahmed,bilal@example.com,0300 1111111,Karachi,medium\n"  # line 3: new
    "Bilal A.,,+92 300 1111111,,\n"  # line 4: same phone as line 3
    "Sara,not-an-email,,,\n"  # line 5: skipped
    ",nobody@example.com,,,\n"  # line 6: skipped (no name)
    "Zain Malik,zain@example.com,,Islamabad,HIGH\n"  # line 7: new
)


def dispatch() -> None:
    with SessionLocal() as db:
        ai_task_service.dispatch_events(db)


def count(model: Any, *where: Any) -> int:
    with SessionLocal() as db, system_context(db):
        return db.scalar(select(func.count()).select_from(model).where(*where)) or 0


def new_lead(client: TestClient, name: str, email: str, **extra: Any) -> dict[str, Any]:
    response = client.post(f"{API}/leads", json={"first_name": name, "email": email, **extra})
    assert response.status_code == 201, response.text
    return response.json()["lead"]  # type: ignore[no-any-return]


def upload(client: TestClient, data: str | bytes) -> Any:
    body = data.encode() if isinstance(data, str) else data
    return client.post(f"{API}/lead-imports", content=body, headers=CSV_HEADERS)


# ---------------------------------------------------------------- CSV import


def test_csv_import_end_to_end(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    new_lead(owner, "Ayesha", "ayesha@example.com")
    dispatch()  # Ayesha's own "lead created" event is handled before the automation exists
    # An active "new lead" automation must NOT run for imported leads (default).
    workflow = owner.post(f"{API}/workflows", json={}).json()
    saved = owner.patch(
        f"{API}/workflows/{workflow['id']}",
        json={
            "revision": workflow["revision"],
            "definition": {
                "nodes": [
                    {
                        "id": "t",
                        "type": "trigger.lead_created",
                        "config": {},
                        "position": {"x": 0, "y": 0},
                    },
                    {
                        "id": "p",
                        "type": "action.set_priority",
                        "config": {"priority": "low"},
                        "position": {"x": 0, "y": 0},
                    },
                ],
                "edges": [{"id": "t-out-p", "source": "t", "target": "p", "handle": "out"}],
            },
        },
    )
    assert saved.status_code == 200, saved.text
    assert owner.post(f"{API}/workflows/{workflow['id']}/activate").status_code == 200

    uploaded = upload(owner, FILE)
    assert uploaded.status_code == 201, uploaded.text
    item = uploaded.json()
    assert item["status"] == "uploaded" and item["total_rows"] == 6
    assert item["filename"] == "expo-visitors.csv"
    assert item["mapping"] == {
        "Name": "full_name",
        "Email": "email",
        "Mobile": "phone",
        "City": "location",
        "Priority": "priority",
    }
    assert item["sample"][0][0] == "Ayesha Khan"

    preview = owner.post(
        f"{API}/lead-imports/{item['id']}/preview", json={"mapping": item["mapping"]}
    )
    assert preview.status_code == 200, preview.text
    p = preview.json()
    assert (p["create"], p["attach"], p["merge_in_file"], p["skip"]) == (2, 1, 1, 2)
    assert [e["row"] for e in p["errors"]] == [5, 6]
    assert "not a valid email" in p["errors"][0]["message"]
    assert count(Lead) == 1  # the preview saved nothing

    started = owner.post(f"{API}/lead-imports/{item['id']}/start")
    assert started.status_code == 202, started.text
    done = started.json()
    assert done["status"] == "completed"
    assert (done["created_count"], done["attached_count"], done["skipped_count"]) == (2, 2, 2)
    assert done["processed_rows"] == 6
    assert owner.post(f"{API}/lead-imports/{item['id']}/start").status_code == 409

    dispatch()
    assert count(WorkflowRun) == 0  # automations were off for this import
    with SessionLocal() as db, system_context(db):
        leads = {lead.email_normalized: lead for lead in db.scalars(select(Lead)).unique()}
        assert set(leads) == {"ayesha@example.com", "bilal@example.com", "zain@example.com"}
        zain = leads["zain@example.com"]
        assert (zain.source, zain.priority, zain.location) == ("import", "high", "Islamabad")
        assert zain.qualification_status == "not_started"  # no AI unless asked
        assert leads["ayesha@example.com"].location == "Lahore"  # empty field filled
        stored = db.get(LeadImport, uuid.UUID(item["id"]))
        assert stored is not None and stored.file_data is None  # the file is gone
    assert count(Notification, Notification.type == "import.finished") == 1

    errors = owner.get(f"{API}/lead-imports/{item['id']}/errors.csv")
    assert errors.status_code == 200
    assert "not a valid email" in errors.text

    listed = owner.get(f"{API}/lead-imports").json()
    assert listed["items"][0]["id"] == item["id"]
    assert any(f["key"] == "ignore" for f in listed["fields"])


def test_import_checks_files_people_and_options(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    agent = make_client()
    invite_and_join(owner, agent, "bilal@skylinerealty.pk", "sales_agent", "Bilal")
    assert upload(agent, FILE).status_code == 403  # agents can't import

    assert upload(owner, b"PK\x03\x04\x00\x00 xlsx").status_code == 415
    assert upload(owner, "a" * (2 * 1024 * 1024 + 10)).status_code == 413
    assert upload(owner, "name,email\n").status_code == 422

    item = upload(owner, FILE).json()
    no_contact = owner.post(
        f"{API}/lead-imports/{item['id']}/preview",
        json={"mapping": {"Name": "full_name", "Email": "ignore", "Mobile": "ignore"}},
    )
    assert no_contact.status_code == 422
    assert "email or a phone" in no_contact.json()["error"]["message"]
    assert owner.post(f"{API}/lead-imports/{item['id']}/start").status_code == 409  # no preview

    stranger = make_client()
    signup(stranger, email="ceo@otherco.pk", organization="Other Co")
    stranger_member = stranger.get(f"{API}/auth/me").json()["membership_id"]
    foreign_owner = owner.post(
        f"{API}/lead-imports/{item['id']}/preview",
        json={"mapping": item["mapping"], "options": {"owner_membership_id": stranger_member}},
    )
    assert foreign_owner.status_code == 422
    assert stranger.get(f"{API}/lead-imports/{item['id']}").status_code == 404

    cancelled = owner.post(f"{API}/lead-imports/{item['id']}/cancel")
    assert cancelled.json()["status"] == "cancelled"
    assert count(Lead) == 0


# ---------------------------------------------------------------- next actions


def test_next_actions_on_leads_and_dashboard(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    agent = make_client()
    joined = invite_and_join(owner, agent, "bilal@skylinerealty.pk", "sales_agent", "Bilal")
    loose = new_lead(owner, "Nobody's", "loose@example.com")
    mine = new_lead(
        owner, "Owned", "owned@example.com", owner_membership_id=joined["membership_id"]
    )

    items = {i["id"]: i for i in owner.get(f"{API}/leads").json()["items"]}
    assert items[loose["id"]]["next_action"]["code"] == "assign"
    assert items[mine["id"]]["next_action"]["code"] == "first_contact"
    detail = owner.get(f"{API}/leads/{loose['id']}").json()
    assert detail["next_action"]["label"] == "Assign an owner"

    board = owner.get(f"{API}/dashboard/overview").json()
    assert {a["lead_id"] for a in board["next_actions"]} == {loose["id"], mine["id"]}
    agent_board = agent.get(f"{API}/dashboard/overview").json()
    assert [a["lead_id"] for a in agent_board["next_actions"]] == [mine["id"]]


# ---------------------------------------------------------------- search


def test_search_shows_only_what_you_may_see(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    agent = make_client()
    joined = invite_and_join(owner, agent, "bilal@skylinerealty.pk", "sales_agent", "Bilal")
    new_lead(owner, "Hamza", "hamza.one@example.com")
    new_lead(owner, "Hamza", "hamza.two@example.com", owner_membership_id=joined["membership_id"])
    owner.post(f"{API}/workflows", json={"name": "Hamza follow-up"})

    everything = owner.get(f"{API}/search", params={"q": "hamza"}).json()
    assert len(everything["leads"]) == 2
    theirs = agent.get(f"{API}/search", params={"q": "HAMZA"}).json()
    assert [lead["detail"] for lead in theirs["leads"]] == ["hamza.two@example.com"]
    assert theirs["workflows"] == []  # agents can't see automations
    assert owner.get(f"{API}/search", params={"q": "h"}).json()["leads"] == []  # too short
    assert owner.get(f"{API}/search", params={"q": "100%_"}).status_code == 200


# ---------------------------------------------------------------- settings


def test_page_settings_and_admin_sessions(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    saved = owner.put(f"{API}/me/ui-preferences", json={"dashboard_hidden": ["ai", "workflows"]})
    assert saved.status_code == 200
    assert owner.get(f"{API}/me/ui-preferences").json()["dashboard_hidden"] == ["ai", "workflows"]
    assert (
        owner.put(f"{API}/me/ui-preferences", json={"dashboard_hidden": ["Bad Key"]}).status_code
        == 422
    )

    admin = make_client()
    invite_and_join(owner, admin, "sana@skylinerealty.pk", "admin", "Sana")
    agent = make_client()
    invite_and_join(owner, agent, "bilal@skylinerealty.pk", "sales_agent", "Bilal")
    assert agent.get(f"{API}/organizations/current/sessions").status_code == 403

    sessions = {
        s["user_email"]: s for s in admin.get(f"{API}/organizations/current/sessions").json()
    }
    assert set(sessions) == {
        "ali@skylinerealty.pk",
        "sana@skylinerealty.pk",
        "bilal@skylinerealty.pk",
    }
    assert sessions["ali@skylinerealty.pk"]["can_revoke"] is False  # only the Owner can
    assert (
        admin.delete(
            f"{API}/organizations/current/sessions/{sessions['ali@skylinerealty.pk']['id']}"
        ).status_code
        == 403
    )
    assert (
        admin.delete(
            f"{API}/organizations/current/sessions/{sessions['sana@skylinerealty.pk']['id']}"
        ).status_code
        == 409  # your own: use Sign out
    )
    revoked = admin.delete(
        f"{API}/organizations/current/sessions/{sessions['bilal@skylinerealty.pk']['id']}"
    )
    assert revoked.status_code == 204
    assert agent.get(f"{API}/auth/me").status_code == 401  # signed out

    stranger = make_client()
    signup(stranger, email="ceo@otherco.pk", organization="Other Co")
    theirs = stranger.get(f"{API}/organizations/current/sessions").json()[0]["id"]
    assert owner.delete(f"{API}/organizations/current/sessions/{theirs}").status_code == 404


# ---------------------------------------------------------------- automatic summary


def test_conversation_is_summarized_every_n_messages(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    config = owner.patch(f"{API}/ai-agent/config", json={"auto_summary_after": 2})
    assert config.status_code == 200, config.text
    assert config.json()["auto_summary_after"] == 2

    inquiry(make_client, "Is the 3-bed apartment in DHA still available?")
    dispatch()
    assert count(AITask, AITask.type == "summary") == 0  # one message so far
    inquiry(make_client, "Also, can I visit on Saturday?")
    dispatch()
    assert count(AITask, AITask.type == "summary", AITask.trigger == "auto") == 1
