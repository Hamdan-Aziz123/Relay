"""Public endpoints: no sign-in and no CSRF token (see main.py), protected by
rate limits instead. Used by the hosted inquiry form /f/<slug>."""

from typing import Annotated

from fastapi import APIRouter, Path, status

from app.api.deps import ClientDep, DbSession, LimiterDep
from app.schemas.public import PublicFormOut, PublicInquiryRequest, PublicInquiryResponse
from app.services import public_form_service

router = APIRouter(prefix="/public", tags=["public"])

Slug = Annotated[str, Path(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=60)]


@router.get("/forms/{slug}", response_model=PublicFormOut)
def get_form(slug: Slug, db: DbSession) -> PublicFormOut:
    return public_form_service.describe(db, slug)


@router.post(
    "/forms/{slug}/inquiries",
    response_model=PublicInquiryResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_inquiry(
    slug: Slug, body: PublicInquiryRequest, db: DbSession, client: ClientDep, limiter: LimiterDep
) -> PublicInquiryResponse:
    return public_form_service.submit(db, slug, body, client, limiter)
