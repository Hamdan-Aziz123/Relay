"""Sign-up, sign-in, sign-out, the current user, passwords and sessions.

Every state-changing request needs the CSRF header (see app/main.py); the
frontend's api.ts adds it automatically.
"""

import uuid

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import select

from app.api.deps import (
    ClientDep,
    CurrentAuth,
    DbSession,
    LimiterDep,
    OptionalAuth,
    SettingsDep,
    clear_session_cookie,
    set_session_cookie,
)
from app.core.security import new_token
from app.core.tenancy import use_organization
from app.models import OrganizationMembership
from app.schemas.auth import (
    CreateOrganizationRequest,
    CsrfResponse,
    ForgotPasswordRequest,
    LoginRequest,
    MeResponse,
    PasswordChangeRequest,
    ProfileUpdate,
    ResetPasswordRequest,
    SessionOut,
    SignupRequest,
    SwitchOrganizationRequest,
    VerifyEmailRequest,
)
from app.services import auth_service, organization_service
from app.services.me_service import build_me

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/csrf", response_model=CsrfResponse, summary="Get (or create) the CSRF token")
def csrf_token(request: Request, response: Response, settings: SettingsDep) -> CsrfResponse:
    token = request.cookies.get(settings.csrf_cookie_name) or new_token()
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=token,
        max_age=settings.session_remember_days * 86400,
        httponly=False,  # the frontend must read it to copy it into a header
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/",
    )
    return CsrfResponse(csrf_token=token)


@router.post("/signup", response_model=MeResponse, status_code=status.HTTP_201_CREATED)
def signup(
    body: SignupRequest, response: Response, db: DbSession, client: ClientDep, settings: SettingsDep
) -> MeResponse:
    session, token = auth_service.signup(
        db,
        full_name=body.full_name,
        email=str(body.email),
        password=body.password,
        organization_name=body.organization_name,
        industry=body.industry,
        client=client,
        settings=settings,
    )
    set_session_cookie(response, token, remember=False, settings=settings)
    membership = auth_service.pick_membership(db, session.user, session.active_organization_id)
    if membership:
        use_organization(db, membership.organization_id)
    return build_me(db, session, membership)


@router.post("/login", response_model=MeResponse)
def login(
    body: LoginRequest,
    response: Response,
    db: DbSession,
    client: ClientDep,
    settings: SettingsDep,
    limiter: LimiterDep,
) -> MeResponse:
    session, token = auth_service.login(
        db,
        email=body.email,
        password=body.password,
        remember=body.remember_me,
        client=client,
        settings=settings,
        limiter=limiter,
    )
    set_session_cookie(response, token, remember=body.remember_me, settings=settings)
    membership = auth_service.pick_membership(db, session.user, session.active_organization_id)
    if membership:
        use_organization(db, membership.organization_id)
    return build_me(db, session, membership)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(auth: OptionalAuth, db: DbSession, settings: SettingsDep) -> Response:
    if auth is not None:
        auth_service.logout(db, auth.session)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_session_cookie(response, settings)
    return response


@router.get("/me", response_model=MeResponse)
def me(auth: CurrentAuth, db: DbSession) -> MeResponse:
    return build_me(db, auth.session, auth.membership)


@router.patch("/me", response_model=MeResponse)
def update_profile(body: ProfileUpdate, auth: CurrentAuth, db: DbSession) -> MeResponse:
    user = auth.user
    data = body.model_dump(exclude_unset=True)
    if data.get("full_name"):
        user.full_name = data["full_name"]
    if data.get("timezone"):
        user.timezone = data["timezone"]
    if "email_signature" in data:
        user.email_signature = data["email_signature"] or None
    db.commit()
    return build_me(db, auth.session, auth.membership)


@router.post("/switch-organization", response_model=MeResponse)
def switch_organization(
    body: SwitchOrganizationRequest, auth: CurrentAuth, db: DbSession
) -> MeResponse:
    membership = auth_service.switch_organization(db, auth.session, body.organization_id)
    use_organization(db, membership.organization_id)
    return build_me(db, auth.session, membership)


@router.post("/organizations", response_model=MeResponse, status_code=status.HTTP_201_CREATED)
def create_organization(
    body: CreateOrganizationRequest, auth: CurrentAuth, db: DbSession, client: ClientDep
) -> MeResponse:
    """'Create organization' from the organization switcher. You become its Owner."""
    organization, membership = organization_service.create_organization(
        db, owner=auth.user, name=body.name, industry=body.industry, ip_address=client.ip_address
    )
    auth.session.active_organization_id = organization.id
    auth.user.last_organization_id = organization.id
    db.commit()
    use_organization(db, organization.id)
    membership = db.scalars(
        select(OrganizationMembership).where(OrganizationMembership.id == membership.id)
    ).one()
    return build_me(db, auth.session, membership)


@router.post("/password/change", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    body: PasswordChangeRequest, auth: CurrentAuth, db: DbSession, client: ClientDep
) -> Response:
    auth_service.change_password(
        db,
        session=auth.session,
        current_password=body.current_password,
        new_password=body.new_password,
        client=client,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/password/forgot", status_code=status.HTTP_202_ACCEPTED)
def forgot_password(
    body: ForgotPasswordRequest,
    db: DbSession,
    client: ClientDep,
    settings: SettingsDep,
    limiter: LimiterDep,
) -> dict[str, str]:
    auth_service.request_password_reset(
        db, email=body.email, client=client, settings=settings, limiter=limiter
    )
    return {
        "message": "If an account exists for that email, we've sent a link to reset the password."
    }


@router.post("/verify-email", status_code=status.HTTP_204_NO_CONTENT)
def verify_email(body: VerifyEmailRequest, db: DbSession) -> Response:
    """Open the link from the sign-up email (works signed in or not)."""
    auth_service.verify_email(db, body.token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/verify-email/resend", status_code=status.HTTP_202_ACCEPTED)
def resend_verification(
    auth: CurrentAuth, db: DbSession, settings: SettingsDep, limiter: LimiterDep
) -> dict[str, str]:
    auth_service.resend_verification(db, auth.user, settings, limiter)
    return {"message": f"We sent a new link to {auth.user.email}."}


@router.post("/password/reset", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(body: ResetPasswordRequest, db: DbSession, settings: SettingsDep) -> Response:
    auth_service.reset_password(db, token=body.token, new_password=body.new_password)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_session_cookie(response, settings)  # every session was signed out
    return response


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(auth: CurrentAuth, db: DbSession) -> list[SessionOut]:
    return [
        SessionOut(
            id=s.id,
            created_at=s.created_at,
            last_seen_at=s.last_seen_at,
            expires_at=s.expires_at,
            user_agent=s.user_agent,
            ip_address=s.ip_address,
            remember=s.remember,
            current=s.id == auth.session.id,
        )
        for s in auth_service.list_sessions(db, auth.user.id)
    ]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_session(
    session_id: uuid.UUID,
    auth: CurrentAuth,
    db: DbSession,
    settings: SettingsDep,
) -> Response:
    is_current = session_id == auth.session.id
    auth_service.revoke_session(db, user_id=auth.user.id, session_id=session_id)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    if is_current:
        clear_session_cookie(response, settings)
    return response
