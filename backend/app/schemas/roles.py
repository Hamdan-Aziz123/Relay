"""Roles & permissions: the matrix plus custom roles (Phase 9)."""

import uuid
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from app.core.permissions import Scope


class RoleOut(BaseModel):
    id: uuid.UUID
    key: str
    name: str
    description: str
    is_system: bool
    member_count: int
    permissions: dict[str, Scope]
    can_edit: bool


class MatrixRowOut(BaseModel):
    permission: str
    label: str


class MatrixGroupOut(BaseModel):
    title: str
    rows: list[MatrixRowOut]


class RolesResponse(BaseModel):
    roles: list[RoleOut]
    groups: list[MatrixGroupOut]
    scopable: list[str]
    owner_only: list[str]
    can_manage: bool


RoleName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)]
RoleDescription = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


class RoleCreate(BaseModel):
    name: RoleName
    description: RoleDescription = ""
    copy_from: str | None = Field(default=None, max_length=60)
    permissions: dict[str, str] | None = None


class RoleUpdate(BaseModel):
    name: RoleName | None = None
    description: RoleDescription | None = None
    permissions: dict[str, str] | None = None
