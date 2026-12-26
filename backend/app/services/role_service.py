"""Custom roles (Phase 9, decision D2).

- The four system roles are fixed in code and cannot be edited (a database
  trigger refuses it too). They can be *copied* into a custom role.
- A custom role belongs to one organization and stores its permissions as
  {"leads.view": "assigned", "drafts.approve": "all", ...}.
- "Assigned only" is allowed only where it makes sense (SCOPABLE). Owner-only
  permissions (delete organization) can never be given to a custom role.
- Changing a role changes what its members can do on their next request.
"""

import re
import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.context import MemberContext
from app.core.errors import AppError
from app.core.permissions import (
    ASSIGNABLE_ROLE_KEYS,
    MATRIX,
    OWNER_ONLY,
    PERMISSIONS,
    SCOPABLE,
    SYSTEM_ROLE_KEYS,
    clean_permissions,
    permissions_for_role,
)
from app.models import Invitation, OrganizationMembership, Role
from app.models._types import utcnow
from app.schemas.roles import (
    MatrixGroupOut,
    MatrixRowOut,
    RoleCreate,
    RoleOut,
    RolesResponse,
    RoleUpdate,
)
from app.services import audit_service

MAX_CUSTOM_ROLES = 20


def _can_manage(member: MemberContext) -> bool:
    return member.scope("roles.manage") == "all"


def _custom_roles(db: Session, organization_id: uuid.UUID) -> list[Role]:
    return list(
        db.scalars(
            select(Role)
            .where(Role.organization_id == organization_id)
            .order_by(Role.position, Role.name)
        )
    )


def list_roles(db: Session, member: MemberContext) -> RolesResponse:
    counts = dict(
        db.execute(
            select(OrganizationMembership.role_id, func.count(OrganizationMembership.id))
            .where(
                OrganizationMembership.organization_id == member.organization.id,
                OrganizationMembership.status == "active",
            )
            .group_by(OrganizationMembership.role_id)
        ).all()
    )
    system = [
        r
        for r in db.scalars(
            select(Role).where(Role.organization_id.is_(None)).order_by(Role.position)
        )
        if r.key in SYSTEM_ROLE_KEYS
    ]
    manage = _can_manage(member)
    return RolesResponse(
        roles=[
            RoleOut(
                id=role.id,
                key=role.key,
                name=role.name,
                description=role.description,
                is_system=role.organization_id is None,
                member_count=int(counts.get(role.id, 0)),
                permissions=permissions_for_role(role),
                can_edit=manage and role.organization_id is not None,
            )
            for role in [*system, *_custom_roles(db, member.organization.id)]
        ],
        groups=[
            MatrixGroupOut(
                title=group.title,
                rows=[MatrixRowOut(permission=r.permission, label=r.label) for r in group.rows],
            )
            for group in MATRIX
        ],
        scopable=sorted(SCOPABLE),
        owner_only=sorted(OWNER_ONLY),
        can_manage=manage,
    )


def _require_manage(member: MemberContext) -> None:
    if not _can_manage(member):
        raise AppError("PERMISSION_DENIED", "Only Admins and the Owner manage roles.", 403)


def _validate(raw: dict[str, Any]) -> dict[str, str]:
    for key, value in raw.items():
        if key not in PERMISSIONS:
            raise AppError("VALIDATION_ERROR", f"Unknown permission “{key}”.", 422)
        if key in OWNER_ONLY:
            raise AppError(
                "OWNER_ONLY_PERMISSION", "Deleting the organization stays with the Owner.", 422
            )
        if value not in ("all", "assigned", "none", None):
            raise AppError("VALIDATION_ERROR", f"“{value}” isn't a valid choice.", 422)
        if value == "assigned" and key not in SCOPABLE:
            raise AppError(
                "VALIDATION_ERROR",
                f"“{PERMISSIONS[key]}” can't be limited to assigned leads.",
                422,
            )
    return dict(clean_permissions(raw))


def _role_by_key(db: Session, organization_id: uuid.UUID, key: str) -> Role | None:
    return db.scalar(
        select(Role).where(
            Role.key == key,
            (Role.organization_id.is_(None)) | (Role.organization_id == organization_id),
        )
    )


def _custom(db: Session, member: MemberContext, key: str) -> Role:
    role = db.scalar(
        select(Role)
        .where(Role.key == key, Role.organization_id == member.organization.id)
        .with_for_update()
    )
    if role is None:
        system = _role_by_key(db, member.organization.id, key)
        if system is not None:
            raise AppError("SYSTEM_ROLE", "System roles can't be changed. Copy it instead.", 403)
        raise AppError("ROLE_NOT_FOUND", "This role doesn't exist.", 404)
    return role


def _new_key(db: Session, organization_id: uuid.UUID, name: str) -> str:
    base = "custom_" + (re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:40] or "role")
    key, n = base, 2
    while _role_by_key(db, organization_id, key) is not None:
        key, n = f"{base}_{n}", n + 1
    return key


def _name_taken(
    db: Session, organization_id: uuid.UUID, name: str, exclude: uuid.UUID | None
) -> bool:
    query = select(Role.id).where(
        func.lower(Role.name) == name.lower(),
        (Role.organization_id.is_(None)) | (Role.organization_id == organization_id),
    )
    if exclude:
        query = query.where(Role.id != exclude)
    return db.scalar(query) is not None


def create_role(db: Session, member: MemberContext, body: RoleCreate) -> Role:
    _require_manage(member)
    org = member.organization.id
    if len(_custom_roles(db, org)) >= MAX_CUSTOM_ROLES:
        raise AppError(
            "ROLE_LIMIT", f"An organization can have {MAX_CUSTOM_ROLES} custom roles.", 409
        )
    if _name_taken(db, org, body.name, None):
        raise AppError(
            "NAME_TAKEN", "A role with this name already exists.", 409, {"name": "Taken"}
        )
    if body.permissions is not None:
        permissions = _validate(body.permissions)
    elif body.copy_from:
        source = _role_by_key(db, org, body.copy_from)
        if source is None:
            raise AppError("ROLE_NOT_FOUND", "The role to copy doesn't exist.", 404)
        permissions = dict(clean_permissions(permissions_for_role(source)))
    else:
        permissions = {
            "leads.view": "assigned",
            "leads.create": "all",
            "dashboard.view": "assigned",
        }
    role = Role(
        organization_id=org,
        key=_new_key(db, org, body.name),
        name=body.name,
        description=body.description,
        is_system=False,
        position=100 + len(_custom_roles(db, org)),
        permissions=permissions,
    )
    db.add(role)
    db.flush()
    audit_service.record(
        db,
        organization_id=org,
        actor_user_id=member.user.id,
        action="role.created",
        entity_type="role",
        entity_id=role.id,
        details={"name": role.name, "copied_from": body.copy_from, "permissions": permissions},
    )
    db.commit()
    return role


def update_role(db: Session, member: MemberContext, key: str, body: RoleUpdate) -> Role:
    _require_manage(member)
    role = _custom(db, member, key)
    before = {"name": role.name, "permissions": dict(role.permissions)}
    if body.name is not None and body.name != role.name:
        if _name_taken(db, member.organization.id, body.name, role.id):
            raise AppError(
                "NAME_TAKEN", "A role with this name already exists.", 409, {"name": "Taken"}
            )
        role.name = body.name
    if body.description is not None:
        role.description = body.description
    if body.permissions is not None:
        role.permissions = _validate(body.permissions)
    role.updated_at = utcnow()
    audit_service.record(
        db,
        organization_id=member.organization.id,
        actor_user_id=member.user.id,
        action="role.updated",
        entity_type="role",
        entity_id=role.id,
        details={"before": before, "after": {"name": role.name, "permissions": role.permissions}},
    )
    db.commit()
    return role


def delete_role(db: Session, member: MemberContext, key: str) -> None:
    _require_manage(member)
    role = _custom(db, member, key)
    members = db.scalar(select(func.count()).where(OrganizationMembership.role_id == role.id)) or 0
    pending = (
        db.scalar(
            select(func.count()).where(
                Invitation.role_id == role.id,
                Invitation.accepted_at.is_(None),
                Invitation.revoked_at.is_(None),
            )
        )
        or 0
    )
    if members or pending:
        raise AppError(
            "ROLE_IN_USE",
            f"{members} member(s) and {pending} invitation(s) use this role. "
            "Give them another role first.",
            409,
        )
    audit_service.record(
        db,
        organization_id=member.organization.id,
        actor_user_id=member.user.id,
        action="role.deleted",
        entity_type="role",
        entity_id=role.id,
        details={"name": role.name},
    )
    # Old (accepted or revoked) invitations still point at the role; they go with it.
    db.execute(Invitation.__table__.delete().where(Invitation.role_id == role.id))
    db.delete(role)
    db.commit()


def assignable_role(db: Session, organization_id: uuid.UUID, key: str) -> Role:
    """A role that may be given through an invitation or a role change."""
    if key in ASSIGNABLE_ROLE_KEYS:
        role = _role_by_key(db, organization_id, key)
    elif key.startswith("custom_"):
        role = db.scalar(
            select(Role).where(Role.key == key, Role.organization_id == organization_id)
        )
    else:
        role = None
    if role is None:
        raise AppError(
            "ROLE_NOT_FOUND", "Pick one of your organization's roles.", 422, {"role_key": "Invalid"}
        )
    return role
