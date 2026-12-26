"""Invitations, members and role permissions."""

from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.services import email_service
from tests.helpers import PASSWORD, invite_and_join, last_email_link, login, signup


def test_invitation_lifecycle(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    response = owner.post(
        "/api/v1/team/invitations",
        json={
            "email": "Hina.Akram@skylinerealty.pk",
            "full_name": "Hina Akram",
            "role_key": "sales_agent",
            "message": "Welcome to the team, Hina!",
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["email"] == "hina.akram@skylinerealty.pk"
    email = email_service.MEMORY_OUTBOX[-1]
    assert email.to == "hina.akram@skylinerealty.pk"
    assert "Welcome to the team, Hina!" in email.text

    team = owner.get("/api/v1/team/members").json()
    assert [i["email"] for i in team["invitations"]] == ["hina.akram@skylinerealty.pk"]
    assert team["seats"] == {"used": 1, "pending": 1, "limit": 10}

    duplicate = owner.post(
        "/api/v1/team/invitations",
        json={"email": "hina.akram@skylinerealty.pk", "role_key": "sales_agent"},
    )
    assert duplicate.status_code == 409

    token = last_email_link("/invite/")
    hina = make_client()
    preview = hina.get(f"/api/v1/invitations/{token}").json()
    assert preview["organization_name"] == "Skyline Realty"
    assert preview["role"]["name"] == "Sales Agent"
    assert preview["account_exists"] is False

    joined = hina.post(
        f"/api/v1/invitations/{token}/accept",
        json={"full_name": "Hina Akram", "password": PASSWORD},
    )
    assert joined.status_code == 200, joined.text
    assert joined.json()["role"]["key"] == "sales_agent"
    assert joined.json()["organization"]["name"] == "Skyline Realty"

    # The link works once.
    assert hina.get(f"/api/v1/invitations/{token}").status_code == 404
    team = owner.get("/api/v1/team/members").json()
    assert {m["email"] for m in team["members"]} == {
        "ali@skylinerealty.pk",
        "hina.akram@skylinerealty.pk",
    }
    assert team["invitations"] == []


def test_resend_replaces_the_link_and_revoke_disables_it(
    make_client: Callable[[], TestClient], owner_engine: Engine
) -> None:
    owner = make_client()
    signup(owner)
    invitation = owner.post(
        "/api/v1/team/invitations",
        json={"email": "faisal@skylinerealty.pk", "role_key": "sales_manager"},
    ).json()
    first_token = last_email_link("/invite/")

    too_soon = owner.post(f"/api/v1/team/invitations/{invitation['id']}/resend")
    assert too_soon.status_code == 429
    with owner_engine.begin() as connection:  # pretend it was sent 2 minutes ago
        connection.execute(
            text("UPDATE invitations SET last_sent_at = now() - interval '2 minutes'")
        )
    assert owner.post(f"/api/v1/team/invitations/{invitation['id']}/resend").status_code == 204
    second_token = last_email_link("/invite/")
    assert second_token != first_token

    visitor = make_client()
    assert visitor.get(f"/api/v1/invitations/{first_token}").status_code == 404
    assert visitor.get(f"/api/v1/invitations/{second_token}").status_code == 200

    assert owner.delete(f"/api/v1/team/invitations/{invitation['id']}").status_code == 204
    assert visitor.get(f"/api/v1/invitations/{second_token}").status_code == 404


def test_existing_account_must_sign_in_to_accept(make_client: Callable[[], TestClient]) -> None:
    signup(
        make_client(),
        email="omar@brightline.pk",
        organization="Brightline",
        full_name="Omar Farooq",
    )
    owner = make_client()
    signup(owner)
    owner.post(
        "/api/v1/team/invitations", json={"email": "omar@brightline.pk", "role_key": "admin"}
    )
    token = last_email_link("/invite/")

    stranger = make_client()
    blocked = stranger.post(f"/api/v1/invitations/{token}/accept", json={})
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "SIGN_IN_REQUIRED"

    omar = make_client()
    login(omar, "omar@brightline.pk")
    accepted = omar.post(f"/api/v1/invitations/{token}/accept", json={})
    assert accepted.status_code == 200
    assert accepted.json()["organization"]["name"] == "Skyline Realty"
    assert {o["name"] for o in accepted.json()["organizations"]} == {"Brightline", "Skyline Realty"}


def test_agent_permissions(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    agent = make_client()
    invite_and_join(owner, agent, "bilal@skylinerealty.pk", "sales_agent", "Bilal Qureshi")

    assert agent.get("/api/v1/team/members").status_code == 403
    assert (
        agent.post(
            "/api/v1/team/invitations", json={"email": "x@skylinerealty.pk", "role_key": "admin"}
        ).status_code
        == 403
    )
    assert agent.patch("/api/v1/organizations/current", json={"name": "Hacked"}).status_code == 403
    # Agents can still read the directory and the roles matrix.
    names = [m["full_name"] for m in agent.get("/api/v1/team/directory").json()]
    assert names == ["Ali Raza", "Bilal Qureshi"]
    roles = agent.get("/api/v1/roles").json()
    agent_role = next(r for r in roles["roles"] if r["key"] == "sales_agent")
    assert agent_role["permissions"]["leads.view"] == "assigned"
    assert agent_role["member_count"] == 1


def test_change_role_and_deactivate(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    owner_me = signup(owner)
    agent = make_client()
    invite_and_join(owner, agent, "zara@skylinerealty.pk", "sales_agent", "Zara Hussain")
    members = owner.get("/api/v1/team/members").json()["members"]
    zara = next(m for m in members if m["email"] == "zara@skylinerealty.pk")
    me_row = next(m for m in members if m["is_you"])
    assert me_row["can_manage"] is False
    assert zara["can_manage"] is True

    promoted = owner.patch(f"/api/v1/team/members/{zara['id']}", json={"role_key": "sales_manager"})
    assert promoted.status_code == 204
    assert agent.get("/api/v1/auth/me").json()["role"]["key"] == "sales_manager"

    # Nobody can change the Owner or themselves.
    assert (
        owner.patch(
            f"/api/v1/team/members/{owner_me['membership_id']}", json={"status": "deactivated"}
        ).status_code
        == 403
    )

    off = owner.patch(f"/api/v1/team/members/{zara['id']}", json={"status": "deactivated"})
    assert off.status_code == 204
    # Signed out of this organization immediately.
    assert agent.get("/api/v1/auth/me").status_code == 401
    # Signing in again works, but there is no organization to open.
    me = login(agent, "zara@skylinerealty.pk").json()
    assert me["organization"] is None
    assert agent.get("/api/v1/team/directory").status_code == 403

    assert (
        owner.patch(f"/api/v1/team/members/{zara['id']}", json={"status": "active"}).status_code
        == 204
    )
    assert agent.get("/api/v1/auth/me").json()["organization"]["name"] == "Skyline Realty"


def test_admin_cannot_change_owner(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    owner_me = signup(owner)
    admin = make_client()
    invite_and_join(owner, admin, "omar@skylinerealty.pk", "admin", "Omar Farooq")
    response = admin.patch(
        f"/api/v1/team/members/{owner_me['membership_id']}", json={"role_key": "sales_agent"}
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CANNOT_CHANGE_OWNER"


def test_seat_limit(make_client: Callable[[], TestClient], owner_engine: Engine) -> None:
    owner = make_client()
    signup(owner)
    with owner_engine.begin() as connection:
        connection.execute(text("UPDATE organizations SET seat_limit = 2"))
    assert (
        owner.post(
            "/api/v1/team/invitations",
            json={"email": "a@skylinerealty.pk", "role_key": "sales_agent"},
        ).status_code
        == 201
    )
    full = owner.post(
        "/api/v1/team/invitations", json={"email": "b@skylinerealty.pk", "role_key": "sales_agent"}
    )
    assert full.status_code == 409
    assert full.json()["error"]["code"] == "SEAT_LIMIT_REACHED"


def test_organization_settings(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    updated = owner.patch(
        "/api/v1/organizations/current",
        json={
            "website": "https://skylinerealty.pk",
            "phone": "+92 42 3578 1200",
            "timezone": "Asia/Karachi",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["website"] == "https://skylinerealty.pk"
    assert (
        owner.patch("/api/v1/organizations/current", json={"website": "skyline"}).status_code == 422
    )
    assert owner.patch("/api/v1/organizations/current", json={"currency": "BTC"}).status_code == 422
