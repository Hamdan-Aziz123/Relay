"""Phase 9: custom roles, notifications, dashboard numbers, uploads, deleting an organization."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.core.tenancy import system_context
from app.models import Lead, Organization, OrganizationMembership
from app.services import email_service, notification_service
from tests.helpers import invite_and_join, last_email_link, signup

API = "/api/v1"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def lead(client: TestClient, name: str, **extra: Any) -> dict[str, Any]:
    response = client.post(
        f"{API}/leads", json={"first_name": name, "email": f"{name.lower()}@example.com", **extra}
    )
    assert response.status_code == 201, response.text
    return response.json()["lead"]  # type: ignore[no-any-return]


def stage_ids(client: TestClient) -> dict[str, str]:
    data = client.get(f"{API}/pipeline").json()
    return {c["stage"]["name"]: c["stage"]["id"] for c in data["columns"]}


def set_lead(lead_id: str, **values: Any) -> None:
    with SessionLocal() as db, system_context(db):
        row = db.get(Lead, uuid.UUID(lead_id))
        assert row is not None
        for key, value in values.items():
            setattr(row, key, value)
        db.commit()


def kpis(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {k["key"]: k for k in data["kpis"]}


# ---------------------------------------------------------------- custom roles


def test_custom_role_controls_access(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    manager = make_client()
    invite_and_join(owner, manager, "sara@skylinerealty.pk", "sales_manager", "Sara")
    coordinator = make_client()
    joined = invite_and_join(owner, coordinator, "hina@skylinerealty.pk", "sales_agent", "Hina")

    created = owner.post(
        f"{API}/roles", json={"name": "Listing Coordinator", "copy_from": "sales_agent"}
    )
    assert created.status_code == 201, created.text
    role = next(r for r in created.json()["roles"] if r["name"] == "Listing Coordinator")
    assert role["key"] == "custom_listing_coordinator"
    assert role["is_system"] is False and role["can_edit"] is True
    assert role["permissions"]["leads.view"] == "assigned"

    refused = [
        {"org.delete": "all"},
        {"team.manage": "assigned"},
        {"not.a.permission": "all"},
    ]
    for permissions in refused:
        bad = owner.patch(f"{API}/roles/{role['key']}", json={"permissions": permissions})
        assert bad.status_code == 422, permissions
    assert owner.patch(f"{API}/roles/owner", json={"name": "Boss"}).status_code == 403
    assert manager.post(f"{API}/roles", json={"name": "Nope"}).status_code == 403

    updated = owner.patch(
        f"{API}/roles/{role['key']}",
        json={
            "permissions": {
                "leads.view": "all",
                "meetings.manage": "assigned",
                "dashboard.view": "all",
            }
        },
    )
    assert updated.status_code == 200, updated.text

    change = owner.patch(
        f"{API}/team/members/{joined['membership_id']}", json={"role_key": role["key"]}
    )
    assert change.status_code == 204, change.text
    me = coordinator.get(f"{API}/auth/me").json()
    assert me["role"]["name"] == "Listing Coordinator"
    assert me["permissions"] == {
        "leads.view": "all",
        "meetings.manage": "assigned",
        "dashboard.view": "all",
    }
    lead(owner, "Imran")
    assert coordinator.get(f"{API}/leads").json()["total"] == 1  # leads.view = all
    assert (
        coordinator.post(f"{API}/leads", json={"first_name": "X", "email": "x@x.pk"}).status_code
        == 403
    )
    assert coordinator.get(f"{API}/workflows").status_code == 403
    assert coordinator.get(f"{API}/dashboard/overview").status_code == 200

    assert owner.delete(f"{API}/roles/{role['key']}").status_code == 409  # in use
    owner.patch(f"{API}/team/members/{joined['membership_id']}", json={"role_key": "sales_agent"})
    assert owner.delete(f"{API}/roles/{role['key']}").status_code == 204

    stranger = make_client()
    signup(stranger, email="ceo@otherco.pk", organization="Other Co")
    other = stranger.post(f"{API}/roles", json={"name": "Listing Coordinator"})
    assert other.status_code == 201  # names are per organization
    other_key = next(r["key"] for r in other.json()["roles"] if not r["is_system"])
    assert owner.patch(f"{API}/roles/{other_key}", json={"name": "Mine"}).status_code == 404
    log = owner.get(f"{API}/organizations/current/audit-logs", params={"action": "role.created"})
    assert log.status_code == 200
    assert log.json()["total"] == 1
    assert manager.get(f"{API}/organizations/current/audit-logs").status_code == 403


# ---------------------------------------------------------------- notifications


def test_notifications_tabs_read_and_mute(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    agent = make_client()
    joined = invite_and_join(owner, agent, "bilal@skylinerealty.pk", "sales_agent", "Bilal")

    first = lead(owner, "Omar", owner_membership_id=joined["membership_id"])
    page = agent.get(f"{API}/notifications").json()
    assert page["unread_count"] == 1
    assert page["items"][0]["category"] == "assignments"
    assert agent.get(f"{API}/notifications", params={"tab": "approvals"}).json()["items"] == []
    assert owner.get(f"{API}/notifications/unread-count").json() == {"unread_count": 0}

    note_id = page["items"][0]["id"]
    assert owner.post(f"{API}/notifications/{note_id}/read").status_code == 204  # not theirs
    assert agent.get(f"{API}/notifications/unread-count").json()["unread_count"] == 1
    agent.post(f"{API}/notifications/{note_id}/read")
    assert agent.get(f"{API}/notifications/unread-count").json()["unread_count"] == 0

    prefs = agent.put(
        f"{API}/me/notification-preferences", json={"muted": ["assignments"], "email_digest": True}
    )
    assert prefs.json() == {"muted": ["assignments"], "email_digest": True}
    lead(owner, "Sana", owner_membership_id=joined["membership_id"])
    assert agent.get(f"{API}/notifications/unread-count").json()["unread_count"] == 0
    assert first["id"]


def test_daily_digest_once_after_nine(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    agent = make_client()
    joined = invite_and_join(owner, agent, "bilal@skylinerealty.pk", "sales_agent", "Bilal")
    agent.put(f"{API}/me/notification-preferences", json={"muted": [], "email_digest": True})
    lead(owner, "Omar", owner_membership_id=joined["membership_id"])
    email_service.MEMORY_OUTBOX.clear()

    base = datetime.now(UTC).astimezone().replace(microsecond=0)
    karachi_0830 = base.astimezone(UTC).replace(hour=3, minute=30, second=0)
    with SessionLocal() as db, system_context(db):
        assert notification_service.send_digests(db, now=karachi_0830) == 0  # before 09:00
        nine_thirty = karachi_0830 + timedelta(hours=1)
        assert notification_service.send_digests(db, now=nine_thirty) == 1
        assert notification_service.send_digests(db, now=nine_thirty + timedelta(hours=2)) == 0
    digests = [m for m in email_service.MEMORY_OUTBOX if m.kind == "digest"]
    assert len(digests) == 1
    assert digests[0].to == "bilal@skylinerealty.pk"
    assert "Omar" in digests[0].text


# ---------------------------------------------------------------- dashboard


def test_dashboard_numbers_match_a_known_dataset(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    agent = make_client()
    joined = invite_and_join(owner, agent, "bilal@skylinerealty.pk", "sales_agent", "Bilal")
    ids = stage_ids(owner)
    now = datetime.now(UTC)

    l1 = lead(owner, "One")
    l2 = lead(owner, "Two", owner_membership_id=joined["membership_id"])
    l3 = lead(owner, "Three")
    l4 = lead(owner, "Four")
    l5 = lead(owner, "Five")
    set_lead(l1["id"], score=80, budget_amount=Decimal("20000000"))
    set_lead(l2["id"], score=65)
    set_lead(l3["id"], score=40)
    set_lead(l4["id"], score=70, budget_amount=Decimal("5000000"))

    for item, stage, extra in (
        (l1, "Won", {}),
        (l3, "Lost", {"lost_reason": "Budget"}),
        (l4, "Won", {}),
    ):
        moved = owner.patch(
            f"{API}/leads/{item['id']}/stage",
            json={"stage_id": ids[stage], "version": item["version"], **extra},
        )
        assert moved.status_code == 200, moved.text
    set_lead(l4["id"], created_at=now - timedelta(days=40), closed_at=now - timedelta(days=35))
    set_lead(l5["id"], created_at=now - timedelta(days=45))

    data = owner.get(f"{API}/dashboard/overview", params={"range": "30d"}).json()
    k = kpis(data)
    assert data["scope"] == "all"
    assert k["total_leads"]["value"] == 5
    assert (k["new_leads"]["value"], k["new_leads"]["previous"], k["new_leads"]["delta_pct"]) == (
        3,
        2,
        50.0,
    )
    assert (k["qualified"]["value"], k["qualified"]["previous"]) == (2, 1)
    assert (k["won"]["value"], k["won"]["previous"], k["won"]["delta_pct"]) == (1, 1, 0.0)
    assert (k["lost"]["value"], k["lost"]["previous"]) == (1, 0)
    assert k["conversion_rate"]["value"] == 50.0
    assert k["conversion_rate"]["previous"] == 100.0
    assert (k["won_value"]["value"], k["won_value"]["previous"]) == (20_000_000, 5_000_000)
    assert k["won_value"]["delta_pct"] == 300.0
    assert k["awaiting_contact"]["value"] == 2  # Two and Five are open and never contacted
    assert k["upcoming_meetings"]["value"] == 0
    assert sum(w["new"] for w in data["weekly"]) == 5
    assert sum(w["won"] for w in data["weekly"]) == 2
    assert len(data["weekly"]) == 12
    assert data["sources"] == [{"source": "manual", "count": 3}]
    by_stage = {s["name"]: s for s in data["pipeline"]}
    assert by_stage["Won"]["count"] == 2
    assert by_stage["Won"]["value"] == 25_000_000
    assert data["workflows"] is not None

    mine = agent.get(f"{API}/dashboard/overview").json()
    assert mine["scope"] == "assigned"
    assert kpis(mine)["total_leads"]["value"] == 1
    assert kpis(mine)["new_leads"]["value"] == 1
    assert mine["workflows"] is None

    csv = owner.get(f"{API}/dashboard/export.csv", params={"range": "30d"})
    assert csv.status_code == 200
    assert csv.headers["content-type"].startswith("text/csv")
    assert "New leads,3.0,2.0,50.0" in csv.text


# ---------------------------------------------------------------- uploads


def test_logo_and_avatar_uploads_are_checked(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    headers = {"Content-Type": "image/png"}
    uploaded = owner.put(f"{API}/organizations/current/logo", content=PNG, headers=headers)
    assert uploaded.status_code == 200, uploaded.text
    logo_url = uploaded.json()["logo_url"]
    assert logo_url.startswith("/api/v1/media/")
    image = owner.get(logo_url)
    assert image.status_code == 200
    assert image.content == PNG
    assert image.headers["x-content-type-options"] == "nosniff"

    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    assert (
        owner.put(f"{API}/organizations/current/logo", content=svg, headers=headers).status_code
        == 415
    )
    huge = PNG + b"\x00" * (600 * 1024)
    assert (
        owner.put(f"{API}/organizations/current/logo", content=huge, headers=headers).status_code
        == 413
    )

    avatar = owner.put(f"{API}/auth/me/avatar", content=PNG, headers=headers)
    assert avatar.status_code == 200, avatar.text
    assert avatar.json()["user"]["avatar_url"].startswith("/api/v1/media/")

    stranger = make_client()
    signup(stranger, email="ceo@otherco.pk", organization="Other Co")
    assert stranger.get(logo_url).status_code == 404  # another organization's logo
    assert make_client().get(logo_url).status_code == 401  # signed out


# ---------------------------------------------------------------- delete organization


def test_owner_deletes_organization_and_nothing_else(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    lead(owner, "Imran")
    owner.put(
        f"{API}/organizations/current/logo", content=PNG, headers={"Content-Type": "image/png"}
    )
    member = make_client()
    signup(member, email="omar@brightline.pk", organization="Brightline")
    owner.post(f"{API}/team/invitations", json={"email": "omar@brightline.pk", "role_key": "admin"})
    token = last_email_link("/invite/")
    assert member.post(f"{API}/invitations/{token}/accept", json={}).status_code == 200
    skyline_id = owner.get(f"{API}/auth/me").json()["organization"]["id"]
    switched = member.post(f"{API}/auth/switch-organization", json={"organization_id": skyline_id})
    assert switched.json()["organization"]["name"] == "Skyline Realty"

    assert (
        member.post(
            f"{API}/organizations/current/delete", json={"confirm_name": "Skyline Realty"}
        ).status_code
        == 403
    )
    wrong = owner.post(f"{API}/organizations/current/delete", json={"confirm_name": "skyline"})
    assert wrong.status_code == 422
    done = owner.post(
        f"{API}/organizations/current/delete", json={"confirm_name": "Skyline Realty"}
    )
    assert done.status_code == 202, done.text

    with SessionLocal() as db, system_context(db):
        names = set(db.scalars(select(Organization.name)))
        assert names == {"Brightline"}
        assert db.scalar(select(func.count()).select_from(Lead)) == 0
        assert db.scalar(select(func.count()).select_from(OrganizationMembership)) == 1
    assert owner.get(f"{API}/auth/me").json()["organization"] is None
    assert member.get(f"{API}/auth/me").json()["organization"]["name"] == "Brightline"
