"""Danger zone and audit log (Phase 9); signed-in sessions of the organization (Phase 10)."""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, delete, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.context import MemberContext
from app.core.database import SessionLocal, run_after_commit
from app.core.errors import AppError
from app.core.permissions import OWNER
from app.core.tenancy import system_context
from app.models import AuditLog, Organization, OrganizationMembership, User, UserSession
from app.schemas.workspace import OrgSessionOut
from app.services import audit_service

logger = logging.getLogger(__name__)


def request_delete(db: Session, member: MemberContext, confirm_name: str, ip: str | None) -> None:
    """Owner only. The organization is locked at once and deleted by a background job."""
    if member.scope("org.delete") != "all":
        raise AppError("PERMISSION_DENIED", "Only the Owner can delete the organization.", 403)
    organization = member.organization
    if confirm_name.strip() != organization.name:
        raise AppError(
            "CONFIRMATION_MISMATCH",
            "Type the organization name exactly to confirm.",
            422,
            {"confirm_name": "Doesn't match"},
        )
    organization.deletion_requested_at = datetime.now(UTC)
    audit_service.record(
        db,
        organization_id=organization.id,
        actor_user_id=member.user.id,
        action="organization.delete_requested",
        entity_type="organization",
        entity_id=organization.id,
        details={"name": organization.name},
        ip_address=ip,
    )
    # The audit log is deleted with the organization; keep a trace in the server log.
    logger.warning("Organization %s deletion requested by user %s", organization.id, member.user.id)
    org_id = str(organization.id)
    if get_settings().ai_task_mode == "celery":
        from app.workers.tasks import delete_organization_task  # late import: avoids a cycle

        run_after_commit(db, lambda: delete_organization_task.delay(org_id))
        db.commit()
    else:
        db.commit()
        delete_organization(org_id)


def delete_organization(organization_id: object) -> bool:
    """Delete the organization and (through ON DELETE CASCADE) everything in it."""
    with SessionLocal() as db, system_context(db):
        org = db.get(Organization, uuid.UUID(str(organization_id)))
        if org is None or org.deletion_requested_at is None:
            return False
        db.execute(delete(Organization).where(Organization.id == org.id))
        db.commit()
    logger.warning("Organization %s deleted", organization_id)
    return True


def audit_log(
    db: Session,
    member: MemberContext,
    *,
    action: str | None,
    page: int,
    page_size: int = 50,
) -> tuple[list[dict[str, object]], int, list[str]]:
    query = (
        select(AuditLog, User.full_name, User.email)
        .outerjoin(User, User.id == AuditLog.actor_user_id)
        .where(AuditLog.organization_id == member.organization.id)
    )
    if action:
        query = query.where(AuditLog.action == action)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.execute(
        query.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    actions = list(
        db.scalars(
            select(AuditLog.action)
            .where(AuditLog.organization_id == member.organization.id)
            .distinct()
            .order_by(AuditLog.action)
        )
    )
    items = [
        {
            "id": log.id,
            "action": log.action,
            "entity_type": log.entity_type,
            "entity_id": log.entity_id,
            "actor_name": name,
            "actor_email": email,
            "details": log.details,
            "ip_address": log.ip_address,
            "created_at": log.created_at,
        }
        for log, name, email in rows
    ]
    return items, total, actions


# ---------------------------------------------------------------- sessions (Phase 10)


def _org_sessions_query(member: MemberContext) -> Select[Any]:
    return (
        select(UserSession, OrganizationMembership)
        .join(
            OrganizationMembership,
            (OrganizationMembership.user_id == UserSession.user_id)
            & (OrganizationMembership.organization_id == member.organization.id),
        )
        .where(
            UserSession.active_organization_id == member.organization.id,
            UserSession.expires_at > datetime.now(UTC),
            OrganizationMembership.status == "active",
        )
    )


def _can_revoke(member: MemberContext, target: OrganizationMembership) -> bool:
    """Only the Owner may sign the Owner out."""
    return target.role.key != OWNER or member.role_key == OWNER


def org_sessions(db: Session, member: MemberContext) -> list[OrgSessionOut]:
    """Browsers signed in to this organization right now (team.manage)."""
    rows = db.execute(
        _org_sessions_query(member).order_by(UserSession.last_seen_at.desc()).limit(200)
    ).all()
    return [
        OrgSessionOut(
            id=s.id,
            user_name=s.user.full_name,
            user_email=s.user.email,
            role=m.role.name,
            created_at=s.created_at,
            last_seen_at=s.last_seen_at,
            user_agent=s.user_agent,
            ip_address=s.ip_address,
            current=s.id == member.session.id,
            can_revoke=_can_revoke(member, m) and s.id != member.session.id,
        )
        for s, m in rows
    ]


def revoke_org_session(
    db: Session, member: MemberContext, session_id: uuid.UUID, ip: str | None
) -> None:
    row = db.execute(_org_sessions_query(member).where(UserSession.id == session_id)).first()
    if row is None:
        raise AppError("SESSION_NOT_FOUND", "Session not found.", 404)
    session, target = row
    if session.id == member.session.id:
        raise AppError(
            "USE_SIGN_OUT", "To end your own session, use Sign out or Profile → Sessions.", 409
        )
    if not _can_revoke(member, target):
        raise AppError("PERMISSION_DENIED", "Only the Owner can sign the Owner out.", 403)
    audit_service.record(
        db,
        organization_id=member.organization.id,
        actor_user_id=member.user.id,
        action="session.revoked",
        entity_type="user",
        entity_id=session.user_id,
        details={"email": session.user.email},
        ip_address=ip,
    )
    db.execute(delete(UserSession).where(UserSession.id == session.id))
    db.commit()
