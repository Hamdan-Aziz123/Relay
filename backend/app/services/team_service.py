"""Team members and invitations.

Rules (Team board + plan Part 6.3):
- Owners and Admins manage the team. Nobody can change the Owner here, and you
  cannot change or deactivate yourself (ask another admin).
- Invitations expire after 7 days. "Resend" makes a new link (the old one
  stops working) and restarts the 7 days.
- Seats: active members + open invitations may not exceed the organization's
  seat limit (a placeholder number; nothing is billed).
- Deactivating someone signs them out of this organization immediately and
  blocks access until they are reactivated. Their work stays.
"""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.core.permissions import OWNER
from app.core.queries import escape_like
from app.core.security import hash_password, hash_token, new_token, normalize_email
from app.core.tenancy import system_context, use_organization
from app.models import Invitation, Organization, OrganizationMembership, User, UserSession
from app.schemas.auth import RoleRef
from app.schemas.team import (
    DirectoryMember,
    InvitationOut,
    InvitationPreview,
    MemberOut,
    MemberUpdate,
    Seats,
    TeamResponse,
)
from app.services import audit_service, email_service, role_service
from app.services.auth_service import (
    ClientInfo,
    check_new_password,
    create_session,
    delete_sessions,
)

RESEND_COOLDOWN = timedelta(seconds=60)

INVITATION_INVALID = "This invitation link is no longer valid. Ask your admin to send a new one."


def utcnow() -> datetime:
    return datetime.now(UTC)


def _role_ref(membership_or_invite: OrganizationMembership | Invitation) -> RoleRef:
    role = membership_or_invite.role
    return RoleRef(key=role.key, name=role.name)


# ---------------------------------------------------------------- reading


def seats(db: Session, organization: Organization) -> Seats:
    used = db.scalar(
        select(func.count())
        .select_from(OrganizationMembership)
        .where(
            OrganizationMembership.organization_id == organization.id,
            OrganizationMembership.status == "active",
        )
    )
    pending = db.scalar(
        select(func.count())
        .select_from(Invitation)
        .where(
            Invitation.organization_id == organization.id,
            Invitation.accepted_at.is_(None),
            Invitation.revoked_at.is_(None),
            Invitation.expires_at > utcnow(),
        )
    )
    return Seats(used=int(used or 0), pending=int(pending or 0), limit=organization.seat_limit)


def can_manage(actor: OrganizationMembership, target: OrganizationMembership) -> bool:
    return target.id != actor.id and target.role.key != OWNER


def list_team(
    db: Session,
    *,
    actor: OrganizationMembership,
    search: str | None,
    role_key: str | None,
    status: str | None,
) -> TeamResponse:
    organization = actor.organization
    query = (
        select(OrganizationMembership)
        .join(User, User.id == OrganizationMembership.user_id)
        .where(OrganizationMembership.organization_id == organization.id)
        .order_by(OrganizationMembership.joined_at, User.full_name)
    )
    if search:
        pattern = f"%{escape_like(search.strip().lower())}%"
        query = query.where(
            func.lower(User.full_name).like(pattern, escape="\\")
            | User.email.like(pattern, escape="\\")
        )
    if status in ("active", "deactivated"):
        query = query.where(OrganizationMembership.status == status)
    members = [m for m in db.scalars(query).unique() if role_key is None or m.role.key == role_key]
    invitations = db.scalars(
        select(Invitation)
        .where(
            Invitation.organization_id == organization.id,
            Invitation.accepted_at.is_(None),
            Invitation.revoked_at.is_(None),
        )
        .order_by(Invitation.created_at.desc())
    ).unique()
    now = utcnow()
    return TeamResponse(
        members=[
            MemberOut(
                id=m.id,
                user_id=m.user_id,
                full_name=m.user.full_name,
                email=m.user.email,
                role=_role_ref(m),
                status="active" if m.status == "active" else "deactivated",
                joined_at=m.joined_at,
                last_active_at=m.last_active_at,
                is_you=m.id == actor.id,
                can_manage=can_manage(actor, m),
            )
            for m in members
        ],
        invitations=[
            InvitationOut(
                id=i.id,
                email=i.email,
                full_name=i.full_name,
                role=_role_ref(i),
                invited_by_name=i.invited_by.full_name if i.invited_by else None,
                expires_at=i.expires_at,
                last_sent_at=i.last_sent_at,
                status="pending" if i.expires_at > now else "expired",
            )
            for i in invitations
        ],
        seats=seats(db, organization),
    )


def directory(db: Session, organization_id: uuid.UUID) -> list[DirectoryMember]:
    members = db.scalars(
        select(OrganizationMembership)
        .join(User, User.id == OrganizationMembership.user_id)
        .where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.status == "active",
        )
        .order_by(User.full_name)
    ).unique()
    return [
        DirectoryMember(
            membership_id=m.id, user_id=m.user_id, full_name=m.user.full_name, role=_role_ref(m)
        )
        for m in members
    ]


# ---------------------------------------------------------------- members


def update_member(
    db: Session,
    *,
    actor: OrganizationMembership,
    membership_id: uuid.UUID,
    changes: MemberUpdate,
    client: ClientInfo,
) -> None:
    target = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.id == membership_id,
            OrganizationMembership.organization_id == actor.organization_id,
        )
    )
    if target is None:
        raise AppError("MEMBER_NOT_FOUND", "Member not found.", 404)
    if target.id == actor.id:
        raise AppError("CANNOT_CHANGE_SELF", "You can't change your own role or status.", 403)
    if target.role.key == OWNER:
        raise AppError("CANNOT_CHANGE_OWNER", "The Owner's role and access can't be changed.", 403)

    if changes.role_key and changes.role_key != target.role.key:
        old = target.role.key
        new_role = role_service.assignable_role(db, actor.organization_id, changes.role_key)
        target.role_id = new_role.id
        target.role = new_role
        audit_service.record(
            db,
            organization_id=actor.organization_id,
            actor_user_id=actor.user_id,
            action="member.role_changed",
            entity_type="membership",
            entity_id=target.id,
            details={"from": old, "to": changes.role_key},
            ip_address=client.ip_address,
        )

    if changes.status and changes.status != target.status:
        if changes.status == "active":
            current = seats(db, actor.organization)
            if current.used >= current.limit:
                raise AppError("SEAT_LIMIT_REACHED", "All seats are in use.", 409)
            target.deactivated_at = None
        else:
            target.deactivated_at = utcnow()
            # Sign them out of this organization right away.
            delete_sessions(db, target.user_id, organization_id=actor.organization_id)
        target.status = changes.status
        audit_service.record(
            db,
            organization_id=actor.organization_id,
            actor_user_id=actor.user_id,
            action="member.reactivated" if changes.status == "active" else "member.deactivated",
            entity_type="membership",
            entity_id=target.id,
            ip_address=client.ip_address,
        )
    db.commit()


# ---------------------------------------------------------------- invitations


def _accept_url(settings: Settings, token: str) -> str:
    return f"{settings.app_base_url}/invite/{token}"


def _send_invitation(invitation: Invitation, token: str, inviter: User, settings: Settings) -> None:
    email_service.send_email(
        email_service.invitation_email(
            to=invitation.email,
            organization_name=invitation.organization.name,
            inviter_name=inviter.full_name,
            role_name=invitation.role.name,
            accept_url=_accept_url(settings, token),
            valid_days=settings.invitation_valid_days,
            personal_message=invitation.message,
        ),
        settings,
    )


def invite(
    db: Session,
    *,
    actor: OrganizationMembership,
    email: str,
    full_name: str | None,
    role_key: str,
    message: str | None,
    client: ClientInfo,
    settings: Settings,
) -> Invitation:
    organization = actor.organization
    email = normalize_email(email)

    existing_member = db.scalar(
        select(OrganizationMembership)
        .join(User, User.id == OrganizationMembership.user_id)
        .where(OrganizationMembership.organization_id == organization.id, User.email == email)
    )
    if existing_member is not None:
        if existing_member.status == "active":
            raise AppError(
                "ALREADY_MEMBER",
                "This person is already a member.",
                409,
                {"email": "Already a member."},
            )
        raise AppError(
            "MEMBER_DEACTIVATED",
            "This person was deactivated. Reactivate them from the members list instead.",
            409,
            {"email": "Deactivated member: reactivate instead."},
        )

    now = utcnow()
    open_invite = db.scalar(
        select(Invitation).where(
            Invitation.organization_id == organization.id,
            Invitation.email == email,
            Invitation.accepted_at.is_(None),
            Invitation.revoked_at.is_(None),
        )
    )
    if open_invite is not None:
        if open_invite.expires_at > now:
            raise AppError(
                "INVITATION_EXISTS",
                "An invitation for this email is already pending. Use Resend instead.",
                409,
                {"email": "Invitation already pending."},
            )
        open_invite.revoked_at = now  # expired: replace it with a fresh one
        db.flush()

    current = seats(db, organization)
    if current.used + current.pending >= current.limit:
        raise AppError(
            "SEAT_LIMIT_REACHED",
            f"All {current.limit} seats are in use. "
            "Deactivate a member or revoke an invitation first.",
            409,
        )

    token = new_token()
    invitation = Invitation(
        organization_id=organization.id,
        email=email,
        full_name=full_name,
        role_id=role_service.assignable_role(db, organization.id, role_key).id,
        token_hash=hash_token(token),
        message=message or None,
        invited_by_user_id=actor.user_id,
        expires_at=now + timedelta(days=settings.invitation_valid_days),
        last_sent_at=now,
    )
    db.add(invitation)
    try:
        db.flush()
    except IntegrityError as exc:  # someone invited the same email at the same moment
        db.rollback()
        raise AppError(
            "INVITATION_EXISTS", "An invitation for this email is already pending.", 409
        ) from exc
    audit_service.record(
        db,
        organization_id=organization.id,
        actor_user_id=actor.user_id,
        action="invitation.created",
        entity_type="invitation",
        entity_id=invitation.id,
        details={"email": email, "role": role_key},
        ip_address=client.ip_address,
    )
    db.commit()
    db.refresh(invitation)
    _send_invitation(invitation, token, actor.user, settings)
    return invitation


def _open_invitation(
    db: Session, actor: OrganizationMembership, invitation_id: uuid.UUID
) -> Invitation:
    invitation = db.scalar(
        select(Invitation).where(
            Invitation.id == invitation_id,
            Invitation.organization_id == actor.organization_id,
            Invitation.accepted_at.is_(None),
            Invitation.revoked_at.is_(None),
        )
    )
    if invitation is None:
        raise AppError("INVITATION_NOT_FOUND", "Invitation not found.", 404)
    return invitation


def resend(
    db: Session,
    *,
    actor: OrganizationMembership,
    invitation_id: uuid.UUID,
    client: ClientInfo,
    settings: Settings,
) -> None:
    invitation = _open_invitation(db, actor, invitation_id)
    now = utcnow()
    if now - invitation.last_sent_at < RESEND_COOLDOWN:
        raise AppError(
            "RESEND_TOO_SOON", "This invitation was just sent. Try again in a minute.", 429
        )
    token = new_token()
    invitation.token_hash = hash_token(token)
    invitation.expires_at = now + timedelta(days=settings.invitation_valid_days)
    invitation.last_sent_at = now
    audit_service.record(
        db,
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        action="invitation.resent",
        entity_type="invitation",
        entity_id=invitation.id,
        ip_address=client.ip_address,
    )
    db.commit()
    _send_invitation(invitation, token, actor.user, settings)


def revoke(
    db: Session, *, actor: OrganizationMembership, invitation_id: uuid.UUID, client: ClientInfo
) -> None:
    invitation = _open_invitation(db, actor, invitation_id)
    invitation.revoked_at = utcnow()
    audit_service.record(
        db,
        organization_id=actor.organization_id,
        actor_user_id=actor.user_id,
        action="invitation.revoked",
        entity_type="invitation",
        entity_id=invitation.id,
        ip_address=client.ip_address,
    )
    db.commit()


def _find_valid_invitation(db: Session, token: str, *, lock: bool = False) -> Invitation:
    """Look up an invitation by its secret token, across organizations.

    The token is the only proof the visitor has, so this is one of the few
    deliberate RLS bypasses (see core/tenancy.py).
    """
    with system_context(db):
        query = select(Invitation).where(Invitation.token_hash == hash_token(token))
        if lock:
            query = query.with_for_update(of=Invitation)
        invitation = db.scalar(query)
    if (
        invitation is None
        or invitation.accepted_at is not None
        or invitation.revoked_at is not None
        or invitation.expires_at <= utcnow()
    ):
        raise AppError("INVITATION_INVALID", INVITATION_INVALID, 404)
    return invitation


def preview_invitation(db: Session, token: str, signed_in_user: User | None) -> InvitationPreview:
    invitation = _find_valid_invitation(db, token)
    account_exists = db.scalar(select(User.id).where(User.email == invitation.email)) is not None
    return InvitationPreview(
        organization_name=invitation.organization.name,
        email=invitation.email,
        full_name=invitation.full_name,
        role=_role_ref(invitation),
        invited_by_name=invitation.invited_by.full_name if invitation.invited_by else None,
        expires_at=invitation.expires_at,
        account_exists=account_exists,
        signed_in_email=signed_in_user.email if signed_in_user else None,
    )


def accept_invitation(
    db: Session,
    *,
    token: str,
    signed_in_user: User | None,
    current_session: UserSession | None,
    full_name: str | None,
    password: str | None,
    client: ClientInfo,
    settings: Settings,
) -> tuple[UserSession | None, str | None]:
    """Join the organization.

    - Existing account: you must be signed in as the invited email.
    - New account: give your name and a password; you are signed in afterwards.

    Returns (new session, token) when a new account was created, else (None, None)
    and the current session switches to the organization.
    """
    invitation = _find_valid_invitation(db, token, lock=True)
    use_organization(db, invitation.organization_id)
    user = db.scalar(select(User).where(User.email == invitation.email))
    new_session: UserSession | None = None
    new_token_value: str | None = None

    if user is not None:
        if signed_in_user is None or signed_in_user.id != user.id:
            raise AppError(
                "SIGN_IN_REQUIRED",
                f"Sign in as {invitation.email} to accept this invitation.",
                409,
            )
    else:
        if not full_name or not password:
            fields = {}
            if not full_name:
                fields["full_name"] = "Required"
            if not password:
                fields["password"] = "Required"  # noqa: S105 - an error message, not a password
            raise AppError(
                "VALIDATION_ERROR", "Enter your name and choose a password.", 422, fields
            )
        check_new_password(password, invitation.email)
        user = User(
            email=invitation.email,
            full_name=full_name,
            password_hash=hash_password(password),
            email_verified_at=utcnow(),  # they proved access by opening the emailed link
        )
        db.add(user)
        db.flush()

    membership = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == invitation.organization_id,
            OrganizationMembership.user_id == user.id,
        )
    )
    if membership is None:
        membership = OrganizationMembership(
            organization_id=invitation.organization_id,
            user_id=user.id,
            role_id=invitation.role_id,
            status="active",
            invited_by_user_id=invitation.invited_by_user_id,
        )
        db.add(membership)
    elif membership.status != "active":
        raise AppError(
            "MEMBER_DEACTIVATED",
            "Your access to this organization was turned off. Ask an admin to reactivate you.",
            403,
        )

    invitation.accepted_at = utcnow()
    invitation.accepted_user_id = user.id
    user.last_organization_id = invitation.organization_id
    db.flush()
    audit_service.record(
        db,
        organization_id=invitation.organization_id,
        actor_user_id=user.id,
        action="invitation.accepted",
        entity_type="membership",
        entity_id=membership.id,
        details={"role": invitation.role.key},
        ip_address=client.ip_address,
    )

    if signed_in_user is not None and signed_in_user.id == user.id and current_session is not None:
        current_session.active_organization_id = invitation.organization_id
    else:
        new_session, new_token_value = create_session(
            db,
            user,
            remember=False,
            organization_id=invitation.organization_id,
            client=client,
            settings=settings,
        )
    db.commit()
    return new_session, new_token_value
