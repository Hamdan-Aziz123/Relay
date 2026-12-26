"""Danger zone and audit log (Phase 9)."""

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.context import MemberContext
from app.core.database import SessionLocal, run_after_commit
from app.core.errors import AppError
from app.core.tenancy import system_context
from app.models import AuditLog, Organization, User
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
