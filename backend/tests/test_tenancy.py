"""Tenant isolation: one organization must never see or change another's data.

Checked at two levels:
1. through the API (IDs from another organization behave as "not found"),
2. directly in PostgreSQL (row-level security as the limited relay_app role).
"""

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError

from tests.helpers import invite_and_join, signup


def _two_organizations(
    make_client: Callable[[], TestClient],
) -> tuple[TestClient, TestClient, dict, dict]:
    skyline = make_client()
    skyline_me = signup(skyline)
    brightline = make_client()
    brightline_me = signup(
        brightline, email="omar@brightline.pk", organization="Brightline Marketing"
    )
    return skyline, brightline, skyline_me, brightline_me


def test_api_hides_other_organizations(make_client: Callable[[], TestClient]) -> None:
    skyline, brightline, _, brightline_me = _two_organizations(make_client)
    invitation = brightline.post(
        "/api/v1/team/invitations", json={"email": "sana@brightline.pk", "role_key": "sales_agent"}
    ).json()
    member = make_client()
    invite_and_join(brightline, member, "imran@brightline.pk", "sales_agent", "Imran Butt")
    brightline_members = brightline.get("/api/v1/team/members").json()["members"]
    imran = next(m for m in brightline_members if m["email"] == "imran@brightline.pk")

    # Skyline's owner tries Brightline's IDs: always "not found".
    assert skyline.post(f"/api/v1/team/invitations/{invitation['id']}/resend").status_code == 404
    assert skyline.delete(f"/api/v1/team/invitations/{invitation['id']}").status_code == 404
    assert (
        skyline.patch(
            f"/api/v1/team/members/{imran['id']}", json={"status": "deactivated"}
        ).status_code
        == 404
    )
    assert (
        skyline.patch(
            f"/api/v1/team/members/{brightline_me['membership_id']}",
            json={"role_key": "sales_agent"},
        ).status_code
        == 404
    )

    # Lists only ever contain your own organization.
    emails = {m["email"] for m in skyline.get("/api/v1/team/members").json()["members"]}
    assert emails == {"ali@skylinerealty.pk"}
    assert skyline.get("/api/v1/team/members").json()["invitations"] == []
    assert {m["full_name"] for m in skyline.get("/api/v1/team/directory").json()} == {"Ali Raza"}


def test_row_level_security_in_postgres(
    make_client: Callable[[], TestClient], owner_engine: Engine
) -> None:
    skyline, brightline, skyline_me, brightline_me = _two_organizations(make_client)
    skyline.post(
        "/api/v1/team/invitations", json={"email": "a@skylinerealty.pk", "role_key": "sales_agent"}
    )
    brightline.post(
        "/api/v1/team/invitations", json={"email": "b@brightline.pk", "role_key": "sales_agent"}
    )

    with owner_engine.connect() as connection:
        connection.execute(text("SET ROLE relay_app"))
        connection.commit()  # keep the role for the rest of this connection

        # No organization chosen: nothing is visible.
        assert connection.execute(text("SELECT count(*) FROM invitations")).scalar() == 0
        connection.rollback()

        with connection.begin():
            connection.execute(
                text("SELECT set_config('app.current_org', :org, true)"),
                {"org": skyline_me["organization"]["id"]},
            )
            emails = connection.execute(text("SELECT email FROM invitations")).scalars().all()
            assert emails == ["a@skylinerealty.pk"]
            audit_orgs = set(
                connection.execute(
                    text("SELECT DISTINCT organization_id::text FROM audit_logs")
                ).scalars()
            )
            assert audit_orgs == {skyline_me["organization"]["id"]}

            # Writing a row for another organization is refused by PostgreSQL itself.
            savepoint = connection.begin_nested()
            with pytest.raises(DBAPIError, match="row-level security"):
                connection.execute(
                    text(
                        "INSERT INTO audit_logs (organization_id, action, entity_type) "
                        "VALUES (:org, 'test', 'test')"
                    ),
                    {"org": brightline_me["organization"]["id"]},
                )
            savepoint.rollback()

            # The app role may not edit audit history or system roles at all.
            for statement in ("DELETE FROM audit_logs", "UPDATE roles SET name = 'x'"):
                savepoint = connection.begin_nested()
                with pytest.raises(DBAPIError, match="permission denied"):
                    connection.execute(text(statement))
                savepoint.rollback()

        # Give the pooled connection back as the owner again, so later tests
        # (which empty the tables with this engine) aren't refused.
        connection.execute(text("RESET ROLE"))
        connection.commit()
