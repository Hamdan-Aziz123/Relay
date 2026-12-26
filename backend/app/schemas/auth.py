"""Request and response shapes for sign-up, sign-in and the current user."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, EmailStr, Field, StringConstraints, field_validator

from app.core.permissions import Scope
from app.schemas.common import Name, Password
from app.schemas.organization import OrganizationOut, check_timezone

Industry = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class RoleRef(BaseModel):
    key: str
    name: str


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    timezone: str
    email_signature: str | None
    avatar_url: str | None = None
    email_verified: bool = True  # False until the sign-up email link is opened (Phase 11)


class OrganizationChoice(BaseModel):
    """An organization the user belongs to (for the organization switcher)."""

    id: uuid.UUID
    name: str
    slug: str
    industry: str
    role: RoleRef
    member_count: int


class SessionInfo(BaseModel):
    id: uuid.UUID
    remember: bool
    created_at: datetime
    expires_at: datetime


class MeResponse(BaseModel):
    user: UserOut
    organization: OrganizationOut | None
    role: RoleRef | None
    membership_id: uuid.UUID | None
    # e.g. {"leads.view": "assigned", "leads.create": "all"}; missing = not allowed
    permissions: dict[str, Scope]
    organizations: list[OrganizationChoice]
    session: SessionInfo


class CsrfResponse(BaseModel):
    csrf_token: str


class SignupRequest(BaseModel):
    full_name: Name
    email: EmailStr
    password: Password
    organization_name: Name
    industry: Industry = "Real Estate"
    accept_terms: bool

    @field_validator("accept_terms")
    @classmethod
    def must_accept(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Please accept the Terms of Service and Privacy Policy.")
        return value


class LoginRequest(BaseModel):
    # Plain text, not EmailStr: a typo should get the same "don't match"
    # message as a wrong password, not a different validation error.
    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=254)]
    password: Password
    remember_me: bool = False


class SwitchOrganizationRequest(BaseModel):
    organization_id: uuid.UUID


class CreateOrganizationRequest(BaseModel):
    name: Name
    industry: Industry = "Real Estate"


class ProfileUpdate(BaseModel):
    full_name: Name | None = None
    timezone: Annotated[str, StringConstraints(max_length=64)] | None = None
    email_signature: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None
    ) = None

    @field_validator("timezone")
    @classmethod
    def known_timezone(cls, value: str | None) -> str | None:
        return check_timezone(value)


class PasswordChangeRequest(BaseModel):
    current_password: Password
    new_password: Password


class ForgotPasswordRequest(BaseModel):
    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=254)]


class VerifyEmailRequest(BaseModel):
    token: Annotated[str, StringConstraints(min_length=20, max_length=200)]


class ResetPasswordRequest(BaseModel):
    token: Annotated[str, StringConstraints(min_length=20, max_length=200)]
    new_password: Password


class SessionOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    user_agent: str | None
    ip_address: str | None
    remember: bool
    current: bool = Field(description="True for the session making this request")
