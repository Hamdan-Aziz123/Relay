"""Shared FastAPI dependencies: database session, the signed-in user, the
active organization, and permission checks.

Typical route:

    @router.patch("/organizations/current")
    Settings = Annotated[MemberContext, Depends(require("org.settings"))]

    def update(body: OrganizationUpdate, member: Settings): ...
        ...

`require(...)` returns 401 when nobody is signed in and 403 when the member's
role lacks the permission. The organization always comes from the session,
never from the request, so one company can never act inside another.
"""

from collections.abc import Callable
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.context import AuthContext, MemberContext
from app.core.database import get_db
from app.core.errors import AppError
from app.core.permissions import permissions_for_role
from app.core.rate_limit import RateLimiter, get_rate_limiter
from app.core.tenancy import use_organization
from app.models import OrganizationMembership
from app.services.auth_service import ClientInfo, pick_membership, resolve_session, utcnow

DbSession = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
LimiterDep = Annotated[RateLimiter, Depends(get_rate_limiter)]

ACTIVITY_TOUCH_INTERVAL = timedelta(minutes=5)


def get_client_info(request: Request, settings: SettingsDep) -> ClientInfo:
    ip = request.client.host if request.client else None
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for", "")
        first = forwarded.split(",")[0].strip()
        if first:
            ip = first[:64]
    return ClientInfo(ip_address=ip, user_agent=request.headers.get("user-agent"))


ClientDep = Annotated[ClientInfo, Depends(get_client_info)]


def get_optional_auth(request: Request, db: DbSession, settings: SettingsDep) -> AuthContext | None:
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        return None
    session = resolve_session(db, token, settings)
    if session is None:
        return None
    user = session.user

    membership: OrganizationMembership | None = None
    if session.active_organization_id is not None:
        membership = db.scalar(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == session.active_organization_id,
                OrganizationMembership.user_id == user.id,
                OrganizationMembership.status == "active",
            )
        )
    if membership is None:
        # Active organization missing or access removed: fall back to another one.
        membership = pick_membership(db, user, None)
        new_org = membership.organization_id if membership else None
        if new_org != session.active_organization_id:
            session.active_organization_id = new_org
            db.commit()

    if membership is not None:
        use_organization(db, membership.organization_id)
        now = utcnow()
        if (
            membership.last_active_at is None
            or now - membership.last_active_at >= ACTIVITY_TOUCH_INTERVAL
        ):
            membership.last_active_at = now
            db.commit()
    return AuthContext(session=session, user=user, membership=membership)


OptionalAuth = Annotated[AuthContext | None, Depends(get_optional_auth)]


def get_auth(auth: OptionalAuth) -> AuthContext:
    if auth is None:
        raise AppError("NOT_AUTHENTICATED", "Please sign in to continue.", 401)
    return auth


CurrentAuth = Annotated[AuthContext, Depends(get_auth)]


def get_member(auth: CurrentAuth) -> MemberContext:
    membership = auth.membership
    if membership is None:
        raise AppError(
            "NO_ORGANIZATION",
            "You're not a member of any organization yet. Create one or accept an invitation.",
            403,
        )
    if membership.organization.deletion_requested_at is not None:
        raise AppError("ORGANIZATION_DELETED", "This organization is being deleted.", 410)
    return MemberContext(
        session=auth.session,
        user=auth.user,
        membership=membership,
        organization=membership.organization,
        role_key=membership.role.key,
        permissions=permissions_for_role(membership.role),
    )


CurrentMember = Annotated[MemberContext, Depends(get_member)]


def require(permission: str) -> Callable[[MemberContext], MemberContext]:
    """Dependency factory: the signed-in member must have `permission`."""

    def check(member: CurrentMember) -> MemberContext:
        if permission not in member.permissions:
            raise AppError("PERMISSION_DENIED", "You don't have permission to do this.", 403)
        return member

    check.__name__ = f"require_{permission.replace('.', '_')}"
    check.required_permission = permission  # type: ignore[attr-defined]  # read by the matrix test
    return check


# ---------------------------------------------------------------- cookies


def set_session_cookie(response: Response, token: str, remember: bool, settings: Settings) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=settings.session_remember_days * 86400 if remember else None,
        httponly=True,  # JavaScript can't read it, so injected scripts can't steal it
        secure=settings.session_cookie_secure,
        samesite="lax",  # not sent on cross-site form posts
        path="/",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
    )
