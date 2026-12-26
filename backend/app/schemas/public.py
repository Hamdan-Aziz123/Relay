"""The public website inquiry form (InquiryForm board). No sign-in."""

import uuid
from typing import Annotated

from pydantic import BaseModel, EmailStr, StringConstraints, field_validator

Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]


class PublicFormOut(BaseModel):
    slug: str
    organization_name: str
    organization_phone: str | None
    headline: str
    title: str
    intro: str
    interest_options: list[str]
    timeline_options: list[str]
    consent_text: str


class PublicInquiryRequest(BaseModel):
    # Created once by the browser per form fill, so a double click or a retry
    # after a network error doesn't create a second inquiry.
    submission_id: uuid.UUID
    full_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
    ]
    email: EmailStr
    phone: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=40)]
    company_name: Short | None = None
    interest: Short | None = None
    budget: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] | None = None
    location: Short | None = None
    timeline: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] | None = None
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
    consent: bool
    # Honeypot: hidden from people, but bots fill every field. Must stay empty.
    website: Annotated[str, StringConstraints(max_length=200)] | None = None

    @field_validator("consent")
    @classmethod
    def must_consent(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Please allow us to contact you about this inquiry.")
        return value


class PublicInquiryResponse(BaseModel):
    reference: str
    message: str
