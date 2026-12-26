"""Team members and invitations (Team board, Invite member modal)."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, StringConstraints

from app.schemas.auth import RoleRef
from app.schemas.common import Name, Password


class MemberOut(BaseModel):
    id: uuid.UUID  # membership id
    user_id: uuid.UUID
    full_name: str
    email: str
    role: RoleRef
    status: Literal["active", "deactivated"]
    joined_at: datetime
    last_active_at: datetime | None
    is_you: bool
    can_manage: bool  # may the current user change this member?


class InvitationOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str | None
    role: RoleRef
    invited_by_name: str | None
    expires_at: datetime
    last_sent_at: datetime
    status: Literal["pending", "expired"]


class Seats(BaseModel):
    used: int
    pending: int
    limit: int


class TeamResponse(BaseModel):
    members: list[MemberOut]
    invitations: list[InvitationOut]
    seats: Seats


class DirectoryMember(BaseModel):
    """Minimal list of active colleagues (for 'Assigned salesperson' pickers)."""

    membership_id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    role: RoleRef


RoleKey = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{1,59}$")]


class MemberUpdate(BaseModel):
    # A system role (admin, sales_manager, sales_agent) or a custom role key (Phase 9).
    role_key: RoleKey | None = None
    status: Literal["active", "deactivated"] | None = None


class InviteRequest(BaseModel):
    email: EmailStr
    full_name: Name | None = None
    role_key: RoleKey
    message: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class InvitationPreview(BaseModel):
    organization_name: str
    email: str
    full_name: str | None
    role: RoleRef
    invited_by_name: str | None
    expires_at: datetime
    account_exists: bool
    signed_in_email: str | None


class AcceptInvitationRequest(BaseModel):
    # Only needed when the invited email has no Relay account yet.
    full_name: Name | None = None
    password: Password | None = None
