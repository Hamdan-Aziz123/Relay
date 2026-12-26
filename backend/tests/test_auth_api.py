"""Sign-up, sign-in, sessions, CSRF and passwords, against a real database."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.services import email_service
from tests.helpers import PASSWORD, invite_and_join, last_email_link, login, signup


def test_signup_creates_owner_organization_and_session(api: TestClient) -> None:
    me = signup(api)
    assert me["user"]["email"] == "ali@skylinerealty.pk"
    assert me["organization"]["name"] == "Skyline Realty"
    assert me["organization"]["slug"] == "skyline-realty"
    assert me["role"]["key"] == "owner"
    assert me["permissions"]["org.delete"] == "all"
    assert [o["name"] for o in me["organizations"]] == ["Skyline Realty"]
    # The session cookie is HttpOnly and works for the next request.
    assert "relay_session" in api.cookies
    assert api.get("/api/v1/auth/me").json()["user"]["full_name"] == "Ali Raza"


def test_signup_rejects_duplicate_email_and_weak_password(api: TestClient) -> None:
    signup(api)
    again = api.post(
        "/api/v1/auth/signup",
        json={
            "full_name": "Other",
            "email": "ALI@skylinerealty.pk",
            "password": PASSWORD,
            "organization_name": "Other Co",
            "accept_terms": True,
        },
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "EMAIL_TAKEN"

    weak = api.post(
        "/api/v1/auth/signup",
        json={
            "full_name": "Zara",
            "email": "zara@skylinerealty.pk",
            "password": "password",
            "organization_name": "Zara Co",
            "accept_terms": True,
        },
    )
    assert weak.status_code == 422
    assert weak.json()["error"]["code"] == "WEAK_PASSWORD"

    no_terms = api.post(
        "/api/v1/auth/signup",
        json={
            "full_name": "Zara",
            "email": "zara@skylinerealty.pk",
            "password": PASSWORD,
            "organization_name": "Zara Co",
            "accept_terms": False,
        },
    )
    assert no_terms.status_code == 422


def test_second_organization_with_same_name_gets_unique_slug(
    make_client: Callable[[], TestClient],
) -> None:
    signup(make_client())
    me = signup(make_client(), email="omar@other.pk", organization="Skyline Realty")
    assert me["organization"]["slug"] == "skyline-realty-2"


def test_me_requires_sign_in(api: TestClient) -> None:
    response = api.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "NOT_AUTHENTICATED"


def test_login_success_and_generic_failure(make_client: Callable[[], TestClient]) -> None:
    signup(make_client())
    browser = make_client()
    wrong = login(browser, "ali@skylinerealty.pk", "Wrong-password-1")
    unknown = login(browser, "nobody@skylinerealty.pk", "Wrong-password-1")
    assert wrong.status_code == unknown.status_code == 401
    # Same message either way: no hint whether the email exists.
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]

    ok = login(browser, "  ALI@skylinerealty.pk ")
    assert ok.status_code == 200
    assert ok.json()["organization"]["name"] == "Skyline Realty"


def test_login_locks_after_five_failures(make_client: Callable[[], TestClient]) -> None:
    signup(make_client())
    browser = make_client()
    for _ in range(5):
        assert login(browser, "ali@skylinerealty.pk", "Wrong-password-1").status_code == 401
    locked = login(browser, "ali@skylinerealty.pk")  # even the right password now waits
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "TOO_MANY_ATTEMPTS"


def test_remember_me_sets_persistent_cookie(make_client: Callable[[], TestClient]) -> None:
    signup(make_client())
    browser = make_client()
    normal = login(browser, "ali@skylinerealty.pk")
    assert "Max-Age" not in normal.headers["set-cookie"]
    remembered = login(browser, "ali@skylinerealty.pk", remember=True)
    assert "Max-Age=2592000" in remembered.headers["set-cookie"]
    assert "HttpOnly" in remembered.headers["set-cookie"]
    assert "SameSite=lax" in remembered.headers["set-cookie"]


def test_logout_ends_the_session(api: TestClient) -> None:
    signup(api)
    token = api.cookies["relay_session"]
    assert api.post("/api/v1/auth/logout").status_code == 204
    api.cookies.set("relay_session", token)  # replaying the old cookie must not work
    assert api.get("/api/v1/auth/me").status_code == 401


def test_idle_session_expires(api: TestClient, owner_engine: Engine) -> None:
    signup(api)
    with owner_engine.begin() as connection:
        connection.execute(
            text("UPDATE user_sessions SET last_seen_at = :t"),
            {"t": datetime.now(UTC) - timedelta(hours=13)},
        )
    assert api.get("/api/v1/auth/me").status_code == 401


def test_csrf_header_is_required(api: TestClient) -> None:
    signup(api)
    without = api.post("/api/v1/auth/logout", headers={"X-CSRF-Token": ""})
    assert without.status_code == 403
    assert without.json()["error"]["code"] == "CSRF_FAILED"
    wrong = api.post("/api/v1/auth/logout", headers={"X-CSRF-Token": "not-the-cookie"})
    assert wrong.status_code == 403


def test_password_change_signs_out_other_browsers(make_client: Callable[[], TestClient]) -> None:
    laptop = make_client()
    signup(laptop)
    phone = make_client()
    assert login(phone, "ali@skylinerealty.pk").status_code == 200

    bad = laptop.post(
        "/api/v1/auth/password/change",
        json={"current_password": "Wrong-password-1", "new_password": "Another-2026-pass"},
    )
    assert bad.status_code == 400

    ok = laptop.post(
        "/api/v1/auth/password/change",
        json={"current_password": PASSWORD, "new_password": "Another-2026-pass"},
    )
    assert ok.status_code == 204
    assert laptop.get("/api/v1/auth/me").status_code == 200  # this browser stays signed in
    assert phone.get("/api/v1/auth/me").status_code == 401  # the other one is signed out
    assert login(phone, "ali@skylinerealty.pk", "Another-2026-pass").status_code == 200


def test_forgot_and_reset_password(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    visitor = make_client()
    # Same answer for known and unknown emails.
    unknown = visitor.post("/api/v1/auth/password/forgot", json={"email": "nobody@x.pk"})
    known = visitor.post("/api/v1/auth/password/forgot", json={"email": "ali@skylinerealty.pk"})
    assert unknown.status_code == known.status_code == 202
    assert unknown.json() == known.json()

    token = last_email_link("/reset-password?token=")
    reset = visitor.post(
        "/api/v1/auth/password/reset", json={"token": token, "new_password": "Brand-new-2026!"}
    )
    assert reset.status_code == 204
    assert owner.get("/api/v1/auth/me").status_code == 401  # signed out everywhere
    reused = visitor.post(
        "/api/v1/auth/password/reset", json={"token": token, "new_password": "Brand-new-2027!"}
    )
    assert reused.status_code == 400
    assert login(visitor, "ali@skylinerealty.pk", "Brand-new-2026!").status_code == 200


def test_create_and_switch_organization(api: TestClient) -> None:
    first = signup(api)
    created = api.post("/api/v1/auth/organizations", json={"name": "Brightline Marketing"})
    assert created.status_code == 201
    assert created.json()["organization"]["name"] == "Brightline Marketing"
    assert len(created.json()["organizations"]) == 2

    back = api.post(
        "/api/v1/auth/switch-organization",
        json={"organization_id": first["organization"]["id"]},
    )
    assert back.status_code == 200
    assert back.json()["organization"]["name"] == "Skyline Realty"


def test_cannot_switch_into_someone_elses_organization(
    make_client: Callable[[], TestClient],
) -> None:
    other = signup(make_client(), email="omar@brightline.pk", organization="Brightline")
    mine = make_client()
    signup(mine)
    response = mine.post(
        "/api/v1/auth/switch-organization",
        json={"organization_id": other["organization"]["id"]},
    )
    assert response.status_code == 404


def test_sessions_list_and_revoke(make_client: Callable[[], TestClient]) -> None:
    laptop = make_client()
    signup(laptop)
    phone = make_client()
    login(phone, "ali@skylinerealty.pk")
    sessions = laptop.get("/api/v1/auth/sessions").json()
    assert len(sessions) == 2
    other = next(s for s in sessions if not s["current"])
    assert laptop.delete(f"/api/v1/auth/sessions/{other['id']}").status_code == 204
    assert phone.get("/api/v1/auth/me").status_code == 401


def test_profile_update(api: TestClient) -> None:
    signup(api)
    updated = api.patch(
        "/api/v1/auth/me", json={"full_name": "Ali R.", "email_signature": "Ali · Skyline"}
    )
    assert updated.status_code == 200
    assert updated.json()["user"]["full_name"] == "Ali R."
    bad = api.patch("/api/v1/auth/me", json={"timezone": "Mars/Olympus"})
    assert bad.status_code == 422


# ---------------------------------------------------------------- email verification (Phase 11)


def test_signup_email_must_be_confirmed_once(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    me = signup(owner)
    assert me["user"]["email_verified"] is False
    token = last_email_link("/verify-email?token=")

    stranger = make_client()  # the link also works in another browser, signed out
    assert stranger.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 204
    assert owner.get("/api/v1/auth/me").json()["user"]["email_verified"] is True
    again = stranger.post("/api/v1/auth/verify-email", json={"token": token})
    assert again.status_code == 400  # one use only
    assert again.json()["error"]["code"] == "VERIFY_LINK_INVALID"
    bogus = stranger.post("/api/v1/auth/verify-email", json={"token": "x" * 43})
    assert bogus.status_code == 400


def test_resend_verification_is_limited(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    for _ in range(3):
        assert owner.post("/api/v1/auth/verify-email/resend").status_code == 202
    assert owner.post("/api/v1/auth/verify-email/resend").status_code == 429
    sent = [m for m in email_service.MEMORY_OUTBOX if m.kind == "verification"]
    assert len(sent) == 4  # sign-up + 3 resends
    assert make_client().post("/api/v1/auth/verify-email/resend").status_code == 401


def test_invited_people_are_already_verified(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    member = make_client()
    invite_and_join(owner, member, "hina@skylinerealty.pk", "sales_agent", "Hina")
    assert member.get("/api/v1/auth/me").json()["user"]["email_verified"] is True
