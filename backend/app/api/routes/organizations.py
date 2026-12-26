"""The active organization: settings, logo, danger zone, audit log."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool

from app.api.deps import ClientDep, CurrentMember, DbSession, MemberContext, require
from app.api.uploads import read_upload
from app.schemas.organization import (
    AuditPage,
    DeleteOrganizationRequest,
    OrganizationOut,
    OrganizationUpdate,
)
from app.schemas.workspace import OrgSessionOut
from app.services import media_service, organization_admin_service, organization_service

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


Admin = Annotated[MemberContext, Depends(require("org.settings"))]


@router.put(
    "/current/logo",
    response_model=OrganizationOut,
    summary="Upload the logo (raw PNG/JPEG/WebP body, max 512 KB)",
)
async def upload_logo(request: Request, member: Admin, db: DbSession) -> OrganizationOut:
    data = await read_upload(request)
    organization = await run_in_threadpool(media_service.set_logo, db, member, data)
    return OrganizationOut.model_validate(organization, from_attributes=True)


@router.delete("/current/logo", response_model=OrganizationOut)
def delete_logo(member: Admin, db: DbSession) -> OrganizationOut:
    organization = media_service.remove_logo(db, member)
    return OrganizationOut.model_validate(organization, from_attributes=True)


@router.post(
    "/current/delete",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Owner only: delete the organization and all its data",
)
def delete_organization(
    body: DeleteOrganizationRequest,
    member: Annotated[MemberContext, Depends(require("org.delete"))],
    db: DbSession,
    client: ClientDep,
) -> Response:
    organization_admin_service.request_delete(db, member, body.confirm_name, client.ip_address)
    return Response(status_code=status.HTTP_202_ACCEPTED)


@router.get("/current/audit-logs", response_model=AuditPage)
def audit_logs(
    member: Annotated[MemberContext, Depends(require("audit.view"))],
    db: DbSession,
    action: str | None = None,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
) -> AuditPage:
    items, total, actions = organization_admin_service.audit_log(
        db, member, action=action, page=page
    )
    return AuditPage.model_validate({"items": items, "total": total, "actions": actions})


TeamAdmin = Annotated[MemberContext, Depends(require("team.manage"))]


@router.get(
    "/current/sessions",
    response_model=list[OrgSessionOut],
    summary="Browsers signed in to this organization (team.manage)",
)
def org_sessions(member: TeamAdmin, db: DbSession) -> list[OrgSessionOut]:
    return organization_admin_service.org_sessions(db, member)


@router.delete("/current/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_org_session(
    session_id: uuid.UUID, member: TeamAdmin, db: DbSession, client: ClientDep
) -> Response:
    organization_admin_service.revoke_org_session(db, member, session_id, client.ip_address)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
