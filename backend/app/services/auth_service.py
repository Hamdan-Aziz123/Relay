"""Sign-up, sign-in, sessions and passwords.

Sessions (decision D1): after a successful sign-in the browser gets a cookie
holding a long random token. The database stores only the token's SHA-256
hash, plus which user it belongs to and when it expires. Signing out, changing
the password or deactivating a member deletes session rows, which signs those
browsers out immediately.

Expiry:
- normal sign-in: ends after 12 hours without activity, and after 7 days at most
- "Remember me for 30 days": ends 30 days after sign-in
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy import delete, select
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.core.rate_limit import RateLimiter
from app.core.security import (
    hash_password,
    hash_token,
    new_token,
    normalize_email,
    password_needs_rehash,
    password_problems,
    verify_password,
)
from app.core.tenancy import use_organization
from app.models import (
    EmailVerificationToken,
    OrganizationMembership,
    PasswordResetToken,
    User,
    UserSession,
)
from app.services import audit_service, email_service, organization_service

logger = logging.getLogger(__name__)

# Throttle "last seen" writes: at most one UPDATE per session every 5 minutes.
TOUCH_INTERVAL = timedelta(minutes=5)
INVALID_LOGIN_MESSAGE = "That email and password don't match. Check them and try again."


def utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class ClientInfo:
    ip_address: str | None
    user_agent: str | None


def check_new_password(password: str, email: str, field: str = "password") -> None:
    problems = password_problems(password, email)
    if problems:
        raise AppError("WEAK_PASSWORD", problems[0], 422, {field: " ".join(problems)})


# ---------------------------------------------------------------- sessions


def create_session(
    db: Session,
    user: User,
    *,
    remember: bool,
    organization_id: uuid.UUID | None,
    client: ClientInfo,
    settings: Settings,
) -> tuple[UserSession, str]:
    """Create a session row and return it with the raw token (for the cookie)."""
    token = new_token()
    now = utcnow()
    lifetime = (
        timedelta(days=settings.session_remember_days)
        if remember
        else timedelta(days=settings.session_max_days)
    )
    session = UserSession(
        user_id=user.id,
        token_hash=hash_token(token),
        active_organization_id=organization_id,
        remember=remember,
        user_agent=(client.user_agent or "")[:300] or None,
        ip_address=client.ip_address,
        created_at=now,
        last_seen_at=now,
        expires_at=now + lifetime,
    )
    db.add(session)
    return session, token


def resolve_session(db: Session, token: str, settings: Settings) -> UserSession | None:
    """Find the live session for a cookie token, or None if missing/expired."""
    session = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
    if session is None:
        return None
    now = utcnow()
    idle_limit = session.last_seen_at + timedelta(hours=settings.session_idle_hours)
    expired = now >= session.expires_at or (not session.remember and now >= idle_limit)
    if expired or not session.user.is_active:
        db.delete(session)
        db.commit()
        return None
    if now - session.last_seen_at >= TOUCH_INTERVAL:
        session.last_seen_at = now
        db.commit()
    return session


def delete_sessions(
    db: Session,
    user_id: uuid.UUID,
    *,
    keep_session_id: uuid.UUID | None = None,
    organization_id: uuid.UUID | None = None,
) -> int:
    statement = delete(UserSession).where(UserSession.user_id == user_id)
    if keep_session_id is not None:
        statement = statement.where(UserSession.id != keep_session_id)
    if organization_id is not None:
        statement = statement.where(UserSession.active_organization_id == organization_id)
    result = cast(CursorResult[Any], db.execute(statement))
    return int(result.rowcount or 0)


def pick_membership(
    db: Session, user: User, preferred_org_id: uuid.UUID | None
) -> OrganizationMembership | None:
    """The organization to open after sign-in: the last one used, else the oldest."""
    memberships = organization_service.active_memberships(db, user.id)
    for membership in memberships:
        if membership.organization_id == preferred_org_id:
            return membership
    return memberships[0] if memberships else None


# ---------------------------------------------------------------- sign up / in / out


def signup(
    db: Session,
    *,
    full_name: str,
    email: str,
    password: str,
    organization_name: str,
    industry: str,
    client: ClientInfo,
    settings: Settings,
) -> tuple[UserSession, str]:
    """Create the user, their organization (they become Owner) and a session."""
    email = normalize_email(email)
    check_new_password(password, email)
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise AppError(
            "EMAIL_TAKEN",
            "An account with this email already exists. Sign in instead.",
            409,
            {"email": "An account with this email already exists."},
        )
    user = User(email=email, full_name=full_name.strip(), password_hash=hash_password(password))
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:  # two sign-ups with the same email at once
        db.rollback()
        raise AppError("EMAIL_TAKEN", "An account with this email already exists.", 409) from exc

    organization, _ = organization_service.create_organization(
        db, owner=user, name=organization_name, industry=industry, ip_address=client.ip_address
    )
    user.last_organization_id = organization.id
    user.last_login_at = utcnow()
    session, token = create_session(
        db, user, remember=False, organization_id=organization.id, client=client, settings=settings
    )
    verify_token = _new_verification(db, user, settings)
    db.commit()
    _send_verification(user, verify_token, settings)
    return session, token


def _login_key(email: str, ip: str | None) -> str:
    return f"login-failures:{email}:{ip or 'unknown'}"


def login(
    db: Session,
    *,
    email: str,
    password: str,
    remember: bool,
    client: ClientInfo,
    settings: Settings,
    limiter: RateLimiter,
) -> tuple[UserSession, str]:
    email = normalize_email(email)
    key = _login_key(email, client.ip_address)
    window = settings.login_lockout_minutes * 60

    if limiter.peek(key).count >= settings.login_max_failures:
        raise AppError(
            "TOO_MANY_ATTEMPTS",
            f"Too many sign-in attempts. Wait {settings.login_lockout_minutes} minutes "
            "or reset your password.",
            429,
        )

    user = db.scalar(select(User).where(User.email == email))
    password_ok = verify_password(password, user.password_hash if user else None)
    if user is None or not password_ok or not user.is_active:
        limiter.increment(key, window)
        logger.info("Failed sign-in attempt")  # no email in logs
        raise AppError("INVALID_CREDENTIALS", INVALID_LOGIN_MESSAGE, 401)

    limiter.reset(key)
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)

    membership = pick_membership(db, user, user.last_organization_id)
    organization_id = membership.organization_id if membership else None
    user.last_login_at = utcnow()
    user.last_organization_id = organization_id
    session, token = create_session(
        db,
        user,
        remember=remember,
        organization_id=organization_id,
        client=client,
        settings=settings,
    )
    if membership is not None:
        use_organization(db, membership.organization_id)
        membership.last_active_at = utcnow()
        audit_service.record(
            db,
            organization_id=membership.organization_id,
            actor_user_id=user.id,
            action="auth.signed_in",
            entity_type="user",
            entity_id=user.id,
            ip_address=client.ip_address,
        )
    db.commit()
    return session, token


def logout(db: Session, session: UserSession) -> None:
    db.delete(session)
    db.commit()


# ---------------------------------------------------------------- organizations


def switch_organization(
    db: Session, session: UserSession, organization_id: uuid.UUID
) -> OrganizationMembership:
    membership = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.user_id == session.user_id,
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.status == "active",
        )
    )
    if membership is None:
        # Same answer whether the organization exists or not.
        raise AppError("ORGANIZATION_NOT_FOUND", "Organization not found.", 404)
    session.active_organization_id = organization_id
    session.user.last_organization_id = organization_id
    db.commit()
    return membership


# ---------------------------------------------------------------- passwords


def change_password(
    db: Session,
    *,
    session: UserSession,
    current_password: str,
    new_password: str,
    client: ClientInfo,
) -> int:
    """Change the password and sign out every *other* browser. Returns how many."""
    user = session.user
    if not verify_password(current_password, user.password_hash):
        raise AppError(
            "INVALID_CURRENT_PASSWORD",
            "Your current password is not correct.",
            400,
            {"current_password": "This is not your current password."},
        )
    check_new_password(new_password, user.email, field="new_password")
    if verify_password(new_password, user.password_hash):
        raise AppError(
            "PASSWORD_UNCHANGED",
            "Choose a password different from your current one.",
            422,
            {"new_password": "Same as your current password."},
        )
    user.password_hash = hash_password(new_password)
    signed_out = delete_sessions(db, user.id, keep_session_id=session.id)
    if session.active_organization_id:
        audit_service.record(
            db,
            organization_id=session.active_organization_id,
            actor_user_id=user.id,
            action="auth.password_changed",
            entity_type="user",
            entity_id=user.id,
            details={"other_sessions_signed_out": signed_out},
            ip_address=client.ip_address,
        )
    db.commit()
    return signed_out


def request_password_reset(
    db: Session, *, email: str, client: ClientInfo, settings: Settings, limiter: RateLimiter
) -> None:
    """Email a reset link if the account exists. Always looks the same to the caller,
    so nobody can use this form to find out which emails have accounts."""
    email = normalize_email(email)
    counter = limiter.increment(f"password-reset:{email}", 3600)
    if counter.count > 5:
        return  # quietly stop: prevents flooding someone's inbox
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not user.is_active:
        return
    token = new_token()
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=utcnow() + timedelta(minutes=settings.password_reset_valid_minutes),
            ip_address=client.ip_address,
        )
    )
    db.commit()
    email_service.send_email(
        email_service.password_reset_email(
            to=user.email,
            reset_url=f"{settings.app_base_url}/reset-password?token={token}",
            valid_minutes=settings.password_reset_valid_minutes,
        ),
        settings,
    )


# ---------------------------------------------------------------- email verification (Phase 11)


def _new_verification(db: Session, user: User, settings: Settings) -> str:
    token = new_token()
    db.add(
        EmailVerificationToken(
            user_id=user.id,
            email=user.email,
            token_hash=hash_token(token),
            expires_at=utcnow() + timedelta(hours=settings.email_verification_valid_hours),
        )
    )
    return token


def _send_verification(user: User, token: str, settings: Settings) -> None:
    email_service.send_email(
        email_service.verification_email(
            to=user.email,
            name=user.full_name,
            verify_url=f"{settings.app_base_url}/verify-email?token={token}",
            valid_hours=settings.email_verification_valid_hours,
        ),
        settings,
    )


def resend_verification(db: Session, user: User, settings: Settings, limiter: RateLimiter) -> None:
    """Send a new link (at most 3 an hour, so nobody can flood a mailbox)."""
    if user.email_verified_at is not None:
        return
    if limiter.increment(f"verify-email:{user.id}", 3600).count > 3:
        raise AppError(
            "TOO_MANY_ATTEMPTS", "We already sent a few links. Check your inbox or try later.", 429
        )
    token = _new_verification(db, user, settings)
    db.commit()
    _send_verification(user, token, settings)


def verify_email(db: Session, token: str) -> User:
    """Mark the email as confirmed. The link works once, before it expires,
    and only for the address it was sent to."""
    record = db.scalar(
        select(EmailVerificationToken)
        .where(EmailVerificationToken.token_hash == hash_token(token))
        .with_for_update()
    )
    now = utcnow()
    user = db.get(User, record.user_id) if record is not None else None
    if (
        record is None
        or user is None
        or record.used_at is not None
        or record.expires_at <= now
        or record.email != user.email
    ):
        raise AppError(
            "VERIFY_LINK_INVALID",
            "This link has expired or was already used. Sign in and ask for a new one.",
            400,
        )
    record.used_at = now
    if user.email_verified_at is None:
        user.email_verified_at = now
    db.flush()  # save "used" first, or the cleanup below would delete this link too
    db.execute(
        delete(EmailVerificationToken).where(
            EmailVerificationToken.user_id == user.id, EmailVerificationToken.used_at.is_(None)
        )
    )
    db.commit()
    return user


def reset_password(db: Session, *, token: str, new_password: str) -> None:
    record = db.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == hash_token(token))
        .with_for_update()
    )
    now = utcnow()
    if record is None or record.used_at is not None or record.expires_at <= now:
        raise AppError(
            "RESET_LINK_INVALID",
            "This reset link has expired or was already used. Ask for a new one.",
            400,
        )
    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        raise AppError("RESET_LINK_INVALID", "This reset link is no longer valid.", 400)
    check_new_password(new_password, user.email, field="new_password")
    user.password_hash = hash_password(new_password)
    record.used_at = now
    db.flush()  # save "used" before the cleanup below runs
    # Any other unused links for this user stop working too.
    db.execute(
        delete(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None)
        )
    )
    delete_sessions(db, user.id)  # sign out everywhere
    db.commit()


# ---------------------------------------------------------------- profile & sessions


def list_sessions(db: Session, user_id: uuid.UUID) -> list[UserSession]:
    return list(
        db.scalars(
            select(UserSession)
            .where(UserSession.user_id == user_id, UserSession.expires_at > utcnow())
            .order_by(UserSession.last_seen_at.desc())
        ).unique()
    )


def revoke_session(db: Session, *, user_id: uuid.UUID, session_id: uuid.UUID) -> None:
    deleted = cast(
        CursorResult[Any],
        db.execute(
            delete(UserSession).where(UserSession.id == session_id, UserSession.user_id == user_id)
        ),
    )
    if not deleted.rowcount:
        raise AppError("SESSION_NOT_FOUND", "Session not found.", 404)
    db.commit()
