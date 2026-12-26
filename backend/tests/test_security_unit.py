"""Unit tests for passwords, tokens, permissions and small helpers (no database)."""

import pytest

from app.core.config import Settings
from app.core.permissions import (
    ADMIN,
    MATRIX,
    OWNER,
    PERMISSIONS,
    ROLE_PERMISSIONS,
    SALES_AGENT,
    SALES_MANAGER,
)
from app.core.queries import escape_like
from app.core.security import (
    hash_password,
    hash_token,
    new_token,
    normalize_email,
    password_problems,
    verify_password,
)
from app.integrations.email.smtp import ExternalSmtpBlockedError, ensure_smtp_allowed
from app.services.email_service import invitation_email
from app.services.organization_service import slugify


@pytest.mark.parametrize(
    ("password", "expected_problem"),
    [
        ("short1!", "12 characters"),
        ("longenoughpassword!", "number"),
        ("longenoughpassword1", "symbol"),
        ("ali.raza-2026!x", "email"),
    ],
)
def test_password_policy_rejects(password: str, expected_problem: str) -> None:
    problems = " ".join(password_problems(password, "ali.raza@skylinerealty.pk"))
    assert expected_problem in problems


def test_password_policy_accepts_good_password() -> None:
    assert password_problems("Skyline-2026-x", "ali@skylinerealty.pk") == []


def test_password_hash_round_trip() -> None:
    hashed = hash_password("Skyline-2026-x")
    assert hashed != "Skyline-2026-x"
    assert verify_password("Skyline-2026-x", hashed)
    assert not verify_password("wrong-password-1!", hashed)
    assert not verify_password("anything", None)  # unknown user: still answers False
    assert not verify_password("anything", "not-a-hash")


def test_tokens_are_random_and_hashed() -> None:
    first, second = new_token(), new_token()
    assert first != second
    assert len(first) >= 40
    assert hash_token(first) != first
    assert hash_token(first) == hash_token(first)


def test_email_normalization() -> None:
    assert normalize_email("  Ali@SkylineRealty.PK ") == "ali@skylinerealty.pk"


def test_permission_matrix_matches_plan() -> None:
    assert set(ROLE_PERMISSIONS) == {OWNER, ADMIN, SALES_MANAGER, SALES_AGENT}
    # Only the Owner may delete the organization.
    assert [role for role, perms in ROLE_PERMISSIONS.items() if "org.delete" in perms] == [OWNER]
    # Agents work on their assigned leads only and cannot manage people.
    agent = ROLE_PERMISSIONS[SALES_AGENT]
    assert agent["leads.view"] == "assigned"
    assert agent["leads.edit"] == "assigned"
    assert "team.manage" not in agent
    assert "leads.assign" not in agent
    assert "drafts.approve" not in agent
    # Managers see everything in the organization (decision D3) but don't manage the team.
    manager = ROLE_PERMISSIONS[SALES_MANAGER]
    assert manager["leads.view"] == "all"
    assert "drafts.approve" in manager
    assert "team.manage" not in manager
    # Every permission used anywhere is defined.
    for perms in ROLE_PERMISSIONS.values():
        assert set(perms) <= set(PERMISSIONS)
    for group in MATRIX:
        for row in group.rows:
            assert row.permission in PERMISSIONS


def test_escape_like() -> None:
    assert escape_like("50%_off\\") == "50\\%\\_off\\\\"


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("Skyline Realty", "skyline-realty"),
        ("  Ali & Sons (Pvt) Ltd. ", "ali-sons-pvt-ltd"),
        ("!!!", "workspace"),
    ],
)
def test_slugify(name: str, slug: str) -> None:
    assert slugify(name) == slug


def test_invitation_email_escapes_html() -> None:
    message = invitation_email(
        to="hina@skylinerealty.pk",
        organization_name="<script>alert(1)</script>",
        inviter_name="Ali",
        role_name="Sales Agent",
        accept_url="http://localhost:3000/invite/abc",
        valid_days=7,
        personal_message="Welcome <b>Hina</b>",
    )
    assert message.html is not None
    assert "<script>" not in message.html
    assert "&lt;script&gt;" in message.html
    assert "http://localhost:3000/invite/abc" in message.text


def test_external_smtp_is_blocked_by_default() -> None:
    settings = Settings(_env_file=None, smtp_host="smtp.gmail.com")  # type: ignore[call-arg]
    with pytest.raises(ExternalSmtpBlockedError):
        ensure_smtp_allowed(settings)
    ensure_smtp_allowed(Settings(_env_file=None, smtp_host="mailpit"))  # type: ignore[call-arg]


def test_production_requires_secure_cookies() -> None:
    with pytest.raises(ValueError, match="SESSION_COOKIE_SECURE"):
        Settings(_env_file=None, app_env="production")  # type: ignore[call-arg]


def test_db_role_name_is_validated() -> None:
    with pytest.raises(ValueError, match="db_app_role"):
        Settings(_env_file=None, db_app_role="relay; DROP TABLE users")  # type: ignore[call-arg]
