"""Organizations: creating them, their settings, and who belongs to them."""

import re
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.permissions import OWNER
from app.core.tenancy import use_organization
from app.models import Organization, OrganizationMembership, Role, User
from app.schemas.organization import OrganizationUpdate
from app.services import audit_service

MAX_SLUG_LENGTH = 48


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:MAX_SLUG_LENGTH].strip("-") or "workspace"


def unique_slug(db: Session, name: str) -> str:
    """'Skyline Realty' → 'skyline-realty', or 'skyline-realty-2' if taken."""
    base = slugify(name)
    taken = set(
        db.scalars(
            select(Organization.slug).where(
                (Organization.slug == base) | Organization.slug.like(f"{base}-%")
            )
        )
    )
    if base not in taken:
        return base
    number = 2
    while f"{base}-{number}" in taken:
        number += 1
    return f"{base}-{number}"


def get_system_role(db: Session, key: str) -> Role:
    role = db.scalar(select(Role).where(Role.key == key, Role.organization_id.is_(None)))
    if role is None:  # only possible if migrations were not applied
        raise RuntimeError(f"System role {key!r} is missing. Run the database migrations.")
    return role


def provision_defaults(db: Session, organization: Organization) -> None:
    """Create the starter records every new organization needs.

    Phase 3 adds the default sales pipeline and public inquiry form here; later
    phases add AI Agent defaults.
    """
    from app.services.pipeline_defaults import create_default_records

    create_default_records(db, organization)


def create_organization(
    db: Session,
    *,
    owner: User,
    name: str,
    industry: str,
    ip_address: str | None = None,
) -> tuple[Organization, OrganizationMembership]:
    """Create an organization with `owner` as its Owner. Caller commits."""
    organization = Organization(name=name.strip(), slug=unique_slug(db, name), industry=industry)
    db.add(organization)
    db.flush()  # assigns organization.id
    use_organization(db, organization.id)
    membership = OrganizationMembership(
        organization_id=organization.id,
        user_id=owner.id,
        role_id=get_system_role(db, OWNER).id,
        status="active",
    )
    db.add(membership)
    provision_defaults(db, organization)
    audit_service.record(
        db,
        organization_id=organization.id,
        actor_user_id=owner.id,
        action="organization.created",
        entity_type="organization",
        entity_id=organization.id,
        details={"name": organization.name},
        ip_address=ip_address,
    )
    db.flush()
    return organization, membership


def update_organization(
    db: Session,
    *,
    organization: Organization,
    changes: OrganizationUpdate,
    actor: User,
    ip_address: str | None,
) -> Organization:
    data = changes.model_dump(exclude_unset=True)
    if "name" in data and data["name"] is None:
        raise AppError(
            "VALIDATION_ERROR", "Organization name is required.", 422, {"name": "Required"}
        )
    changed: list[str] = []
    for field, value in data.items():
        if getattr(organization, field) != value:
            setattr(organization, field, value)
            changed.append(field)
    if changed:
        audit_service.record(
            db,
            organization_id=organization.id,
            actor_user_id=actor.id,
            action="organization.updated",
            entity_type="organization",
            entity_id=organization.id,
            details={"fields": changed},
            ip_address=ip_address,
        )
    db.commit()
    return organization


def active_memberships(db: Session, user_id: uuid.UUID) -> list[OrganizationMembership]:
    return list(
        db.scalars(
            select(OrganizationMembership)
            .where(
                OrganizationMembership.user_id == user_id,
                OrganizationMembership.status == "active",
            )
            .order_by(OrganizationMembership.joined_at)
        ).unique()
    )


def member_counts(db: Session, organization_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not organization_ids:
        return {}
    rows = db.execute(
        select(OrganizationMembership.organization_id, func.count())
        .where(
            OrganizationMembership.organization_id.in_(organization_ids),
            OrganizationMembership.status == "active",
        )
        .group_by(OrganizationMembership.organization_id)
    ).all()
    return {org_id: int(count) for org_id, count in rows}
