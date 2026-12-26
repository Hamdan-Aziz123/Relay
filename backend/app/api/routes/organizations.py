"""The active organization's settings (Organization board, basic fields)."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import ClientDep, CurrentMember, DbSession, MemberContext, require
from app.schemas.organization import OrganizationOut, OrganizationUpdate
from app.services import organization_service

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.get("/current", response_model=OrganizationOut)
def get_current(member: CurrentMember) -> OrganizationOut:
    return OrganizationOut.model_validate(member.organization, from_attributes=True)


@router.patch("/current", response_model=OrganizationOut)
def update_current(
    body: OrganizationUpdate,
    member: Annotated[MemberContext, Depends(require("org.settings"))],
    db: DbSession,
    client: ClientDep,
) -> OrganizationOut:
    organization = organization_service.update_organization(
        db,
        organization=member.organization,
        changes=body,
        actor=member.user,
        ip_address=client.ip_address,
    )
    return OrganizationOut.model_validate(organization, from_attributes=True)
