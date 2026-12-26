"""Roles & permissions matrix (read-only in Phase 2)."""

from pydantic import BaseModel

from app.core.permissions import Scope


class RoleOut(BaseModel):
    key: str
    name: str
    description: str
    is_system: bool
    member_count: int
    permissions: dict[str, Scope]


class MatrixRowOut(BaseModel):
    permission: str
    label: str


class MatrixGroupOut(BaseModel):
    title: str
    rows: list[MatrixRowOut]


class RolesResponse(BaseModel):
    roles: list[RoleOut]
    groups: list[MatrixGroupOut]
