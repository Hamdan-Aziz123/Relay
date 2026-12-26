"""Roles & permissions (read-only matrix in Phase 2; custom roles in Phase 9)."""

from fastapi import APIRouter
from sqlalchemy import func, select

from app.api.deps import CurrentMember, DbSession
from app.core.permissions import MATRIX, SYSTEM_ROLE_KEYS, permissions_for
from app.models import OrganizationMembership, Role
from app.schemas.roles import MatrixGroupOut, MatrixRowOut, RoleOut, RolesResponse

router = APIRouter(prefix="/roles", tags=["roles"])


@router.get("", response_model=RolesResponse)
def list_roles(member: CurrentMember, db: DbSession) -> RolesResponse:
    """Any member may read the matrix: knowing what you can do is not secret."""
    counts = dict(
        db.execute(
            select(Role.key, func.count(OrganizationMembership.id))
            .join(OrganizationMembership, OrganizationMembership.role_id == Role.id)
            .where(
                OrganizationMembership.organization_id == member.organization.id,
                OrganizationMembership.status == "active",
            )
            .group_by(Role.key)
        ).all()
    )
    roles = db.scalars(
        select(Role).where(Role.organization_id.is_(None)).order_by(Role.position)
    ).all()
    return RolesResponse(
        roles=[
            RoleOut(
                key=role.key,
                name=role.name,
                description=role.description,
                is_system=role.is_system,
                member_count=int(counts.get(role.key, 0)),
                permissions=permissions_for(role.key),
            )
            for role in roles
            if role.key in SYSTEM_ROLE_KEYS
        ],
        groups=[
            MatrixGroupOut(
                title=group.title,
                rows=[MatrixRowOut(permission=r.permission, label=r.label) for r in group.rows],
            )
            for group in MATRIX
        ],
    )
