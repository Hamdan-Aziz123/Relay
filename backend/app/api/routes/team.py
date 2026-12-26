"""Team members and invitations (Team board)."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.deps import ClientDep, CurrentMember, DbSession, MemberContext, SettingsDep, require
from app.schemas.auth import RoleRef
from app.schemas.team import (
    DirectoryMember,
    InvitationOut,
    InviteRequest,
    MemberUpdate,
    TeamResponse,
)
from app.services import team_service

router = APIRouter(prefix="/team", tags=["team"])

TeamManager = Annotated[MemberContext, Depends(require("team.manage"))]


@router.get("/members", response_model=TeamResponse)
def list_members(
    member: TeamManager,
    db: DbSession,
    search: Annotated[str | None, Query(max_length=100)] = None,
    role: Literal["owner", "admin", "sales_manager", "sales_agent"] | None = None,
    status_filter: Annotated[Literal["active", "deactivated"] | None, Query(alias="status")] = None,
) -> TeamResponse:
    return team_service.list_team(
        db, actor=member.membership, search=search, role_key=role, status=status_filter
    )


@router.get("/directory", response_model=list[DirectoryMember])
def directory(member: CurrentMember, db: DbSession) -> list[DirectoryMember]:
    """Active colleagues (names and roles only). Any member may see this."""
    return team_service.directory(db, member.organization.id)


@router.patch("/members/{membership_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_member(
    membership_id: uuid.UUID,
    body: MemberUpdate,
    member: TeamManager,
    db: DbSession,
    client: ClientDep,
) -> Response:
    team_service.update_member(
        db, actor=member.membership, membership_id=membership_id, changes=body, client=client
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/invitations", response_model=InvitationOut, status_code=status.HTTP_201_CREATED)
def invite(
    body: InviteRequest,
    member: TeamManager,
    db: DbSession,
    client: ClientDep,
    settings: SettingsDep,
) -> InvitationOut:
    invitation = team_service.invite(
        db,
        actor=member.membership,
        email=str(body.email),
        full_name=body.full_name,
        role_key=body.role_key,
        message=body.message,
        client=client,
        settings=settings,
    )
    return InvitationOut(
        id=invitation.id,
        email=invitation.email,
        full_name=invitation.full_name,
        role=RoleRef(key=invitation.role.key, name=invitation.role.name),
        invited_by_name=member.user.full_name,
        expires_at=invitation.expires_at,
        last_sent_at=invitation.last_sent_at,
        status="pending",
    )


@router.post("/invitations/{invitation_id}/resend", status_code=status.HTTP_204_NO_CONTENT)
def resend(
    invitation_id: uuid.UUID,
    member: TeamManager,
    db: DbSession,
    client: ClientDep,
    settings: SettingsDep,
) -> Response:
    team_service.resend(
        db, actor=member.membership, invitation_id=invitation_id, client=client, settings=settings
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke(
    invitation_id: uuid.UUID, member: TeamManager, db: DbSession, client: ClientDep
) -> Response:
    team_service.revoke(db, actor=member.membership, invitation_id=invitation_id, client=client)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
