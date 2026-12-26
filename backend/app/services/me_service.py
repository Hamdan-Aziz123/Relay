"""Build the "who am I" response used by the whole frontend."""

from sqlalchemy.orm import Session

from app.core.permissions import permissions_for_role
from app.models import OrganizationMembership, UserSession
from app.schemas.auth import MeResponse, OrganizationChoice, RoleRef, SessionInfo, UserOut
from app.schemas.organization import OrganizationOut
from app.services import organization_service


def build_me(
    db: Session, session: UserSession, membership: OrganizationMembership | None
) -> MeResponse:
    user = session.user
    memberships = organization_service.active_memberships(db, user.id)
    counts = organization_service.member_counts(db, [m.organization_id for m in memberships])
    return MeResponse(
        user=UserOut(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            timezone=user.timezone,
            email_signature=user.email_signature,
            avatar_url=user.avatar_path,
            email_verified=user.email_verified_at is not None,
        ),
        organization=(
            OrganizationOut.model_validate(membership.organization, from_attributes=True)
            if membership
            else None
        ),
        role=RoleRef(key=membership.role.key, name=membership.role.name) if membership else None,
        membership_id=membership.id if membership else None,
        permissions=permissions_for_role(membership.role) if membership else {},
        organizations=[
            OrganizationChoice(
                id=m.organization_id,
                name=m.organization.name,
                slug=m.organization.slug,
                industry=m.organization.industry,
                role=RoleRef(key=m.role.key, name=m.role.name),
                member_count=counts.get(m.organization_id, 0),
            )
            for m in memberships
        ],
        session=SessionInfo(
            id=session.id,
            remember=session.remember,
            created_at=session.created_at,
            expires_at=session.expires_at,
        ),
    )
