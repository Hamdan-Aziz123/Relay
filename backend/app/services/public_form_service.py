"""The public website inquiry form at /f/<slug> (InquiryForm board).

Anyone on the internet can submit it, so it is protected differently from the
signed-in app:

- no session or CSRF token (it's meant to be posted from a public page);
- rate limits: 10 submissions per minute per visitor IP and 50 per hour per form;
- a honeypot field that people never see but simple bots fill in;
- strict length limits on every field (schemas/public.py);
- the IP address is stored only as a hash;
- `submission_id` makes a double click or a retry safe (deduplication_service).
"""

import logging
import secrets
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.rate_limit import RateLimiter
from app.core.tenancy import system_context, use_organization
from app.models import Organization, PublicForm
from app.schemas.public import PublicFormOut, PublicInquiryRequest, PublicInquiryResponse
from app.services.auth_service import ClientInfo
from app.services.deduplication_service import InquiryInput, capture
from app.services.normalization import split_name

logger = logging.getLogger(__name__)

PER_IP_PER_MINUTE = 10
PER_FORM_PER_HOUR = 50
FORM_NOT_FOUND = "This inquiry form doesn't exist or is no longer accepting messages."


def find_form(db: Session, slug: str) -> tuple[PublicForm, Organization]:
    # The slug is public; this lookup happens before we know the organization,
    # so it is one of the deliberate RLS bypasses (see core/tenancy.py).
    with system_context(db):
        form = db.scalar(select(PublicForm).where(PublicForm.slug == slug, PublicForm.is_active))
    if form is None:
        raise AppError("FORM_NOT_FOUND", FORM_NOT_FOUND, 404)
    organization = db.get(Organization, form.organization_id)
    if organization is None:
        raise AppError("FORM_NOT_FOUND", FORM_NOT_FOUND, 404)
    return form, organization


def describe(db: Session, slug: str) -> PublicFormOut:
    form, organization = find_form(db, slug)
    return PublicFormOut(
        slug=form.slug,
        organization_name=organization.name,
        organization_phone=organization.phone,
        headline=form.headline,
        title=form.title,
        intro=form.intro,
        interest_options=list(form.interest_options),
        timeline_options=list(form.timeline_options),
        consent_text=form.consent_text,
    )


def submit(
    db: Session,
    slug: str,
    body: PublicInquiryRequest,
    client: ClientInfo,
    limiter: RateLimiter,
) -> PublicInquiryResponse:
    form, organization = find_form(db, slug)

    if limiter.increment(f"inquiry-ip:{client.ip_address}", 60).count > PER_IP_PER_MINUTE or (
        limiter.increment(f"inquiry-form:{form.id}", 3600).count > PER_FORM_PER_HOUR
    ):
        raise AppError(
            "RATE_LIMITED",
            "We're receiving a lot of messages right now. Please try again in a few minutes.",
            429,
        )

    if body.website:
        # A bot filled the hidden field. Answer like a success so it moves on,
        # but store nothing.
        logger.info("Inquiry form honeypot triggered")
        year = datetime.now(UTC).year
        return PublicInquiryResponse(
            reference=f"{form.reference_prefix}-{year}-{secrets.randbelow(9000) + 1000}",
            message=form.success_message,
        )

    use_organization(db, organization.id)
    first_name, last_name = split_name(body.full_name)
    result = capture(
        db,
        organization,
        InquiryInput(
            first_name=first_name,
            last_name=last_name,
            email=str(body.email),
            phone=body.phone,
            source="website_form",
            company_name=body.company_name or None,
            interest=body.interest or None,
            budget_text=body.budget or None,
            location=body.location or None,
            timeline_text=body.timeline or None,
            message=body.message,
            consent=body.consent,
            submission_id=body.submission_id,
            raw_payload=body.model_dump(mode="json", exclude={"website"}),
            ip_address=client.ip_address,
            user_agent=client.user_agent,
        ),
    )
    db.commit()
    return PublicInquiryResponse(
        reference=result.inquiry.reference_code, message=form.success_message
    )
