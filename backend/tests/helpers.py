"""Helpers shared by the database tests."""

from typing import Any

from fastapi.testclient import TestClient

from app.services import email_service

# Test-only password; meets the policy (12+ chars, a number, a symbol).
PASSWORD = "Skyline-2026-x"  # noqa: S105


def signup(
    client: TestClient,
    email: str = "ali@skylinerealty.pk",
    organization: str = "Skyline Realty",
    full_name: str = "Ali Raza",
    password: str = PASSWORD,
) -> dict[str, Any]:
    response = client.post(
        "/api/v1/auth/signup",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
            "organization_name": organization,
            "accept_terms": True,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def login(client: TestClient, email: str, password: str = PASSWORD, remember: bool = False) -> Any:
    return client.post(
        "/api/v1/auth/login", json={"email": email, "password": password, "remember_me": remember}
    )


def last_email_link(prefix: str) -> str:
    """Return the token from the newest email containing `prefix` (e.g. '/invite/')."""
    for message in reversed(email_service.MEMORY_OUTBOX):
        for word in message.text.split():
            if prefix in word:
                return word.split(prefix, 1)[1].strip()
    raise AssertionError(f"No email with {prefix!r}")


def invite_and_join(
    admin: TestClient,
    new_browser: TestClient,
    email: str,
    role_key: str,
    full_name: str = "New Member",
) -> dict[str, Any]:
    """Admin invites `email`; the person opens the link in `new_browser` and joins."""
    response = admin.post("/api/v1/team/invitations", json={"email": email, "role_key": role_key})
    assert response.status_code == 201, response.text
    token = last_email_link("/invite/")
    joined = new_browser.post(
        f"/api/v1/invitations/{token}/accept",
        json={"full_name": full_name, "password": PASSWORD},
    )
    assert joined.status_code == 200, joined.text
    return joined.json()  # type: ignore[no-any-return]
