"""Organization settings (Organization board, basic fields in Phase 2)."""

import uuid
from datetime import datetime
from functools import lru_cache
from typing import Annotated, Literal
from zoneinfo import available_timezones

from pydantic import BaseModel, Field, StringConstraints, field_validator

from app.schemas.common import Name

DATE_FORMATS = ("DD MMM YYYY", "DD/MM/YYYY", "MM/DD/YYYY", "YYYY-MM-DD")
CURRENCIES = ("PKR", "USD", "AED", "GBP", "EUR", "SAR")
INDUSTRIES = (
    "Real Estate",
    "Marketing Agency",
    "Professional Services",
    "Education",
    "Healthcare Services",
    "Retail",
    "Other",
)


@lru_cache
def _timezones() -> frozenset[str]:
    return frozenset(available_timezones())


def check_timezone(value: str | None) -> str | None:
    if value is not None and value not in _timezones():
        raise ValueError("Choose a time zone from the list.")
    return value


class OrganizationOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    industry: str
    website: str | None
    phone: str | None
    description: str | None
    timezone: str
    currency: str
    date_format: str
    language: str
    seat_limit: int
    logo_url: str | None = Field(default=None, validation_alias="logo_path")
    created_at: datetime


class OrganizationUpdate(BaseModel):
    name: Name | None = None
    industry: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)] | None
    ) = None
    website: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None
    phone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None
    description: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None
    ) = None
    timezone: str | None = None
    currency: Literal["PKR", "USD", "AED", "GBP", "EUR", "SAR"] | None = None
    date_format: Literal["DD MMM YYYY", "DD/MM/YYYY", "MM/DD/YYYY", "YYYY-MM-DD"] | None = None
    language: Literal["en"] | None = None

    @field_validator("timezone")
    @classmethod
    def known_timezone(cls, value: str | None) -> str | None:
        return check_timezone(value)

    @field_validator("website")
    @classmethod
    def http_url(cls, value: str | None) -> str | None:
        if value and not value.lower().startswith(("http://", "https://")):
            raise ValueError("Start the website with https://")
        return value or None


class DeleteOrganizationRequest(BaseModel):
    confirm_name: Annotated[str, StringConstraints(max_length=200)]


class AuditEntry(BaseModel):
    id: uuid.UUID
    action: str
    entity_type: str
    entity_id: uuid.UUID | None
    actor_name: str | None
    actor_email: str | None
    details: dict[str, object]
    ip_address: str | None
    created_at: datetime


class AuditPage(BaseModel):
    items: list[AuditEntry]
    total: int
    actions: list[str]
