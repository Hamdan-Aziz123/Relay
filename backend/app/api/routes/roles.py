"""Roles & permissions: the matrix and custom roles (Phase 9)."""

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentMember, DbSession
from app.schemas.roles import RoleCreate, RolesResponse, RoleUpdate
from app.services import role_service

router = APIRouter(prefix="/roles", tags=["roles"])


@router.get("", response_model=RolesResponse)
def list_roles(member: CurrentMember, db: DbSession) -> RolesResponse:
    """Any member may read the matrix: knowing what you can do is not secret."""
    return role_service.list_roles(db, member)


@router.post("", response_model=RolesResponse, status_code=status.HTTP_201_CREATED)
def create_role(body: RoleCreate, member: CurrentMember, db: DbSession) -> RolesResponse:
    role_service.create_role(db, member, body)
    return role_service.list_roles(db, member)


@router.patch("/{key}", response_model=RolesResponse)
def update_role(key: str, body: RoleUpdate, member: CurrentMember, db: DbSession) -> RolesResponse:
    role_service.update_role(db, member, key, body)
    return role_service.list_roles(db, member)


@router.delete("/{key}", status_code=status.HTTP_204_NO_CONTENT)
def delete_role(key: str, member: CurrentMember, db: DbSession) -> Response:
    role_service.delete_role(db, member, key)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
