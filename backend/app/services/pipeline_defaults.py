"""Starter records every new organization gets (called from
organization_service.provision_defaults):

- the default sales pipeline with the six stages from decision D7
  (New, Qualified, Contacted, Proposal, Won, Lost),
- the public website inquiry form at /f/<organization slug>.

Migration 0003 created the same records for organizations that already existed.
"""

from sqlalchemy.orm import Session

from app.models import Organization, Pipeline, PipelineStage, PublicForm
from app.services.normalization import reference_prefix

DEFAULT_STAGES: tuple[tuple[str, str, str], ...] = (
    ("New", "open", "blue"),
    ("Qualified", "open", "violet"),
    ("Contacted", "open", "cyan"),
    ("Proposal", "open", "amber"),
    ("Won", "won", "green"),
    ("Lost", "lost", "slate"),
)

REAL_ESTATE_INTERESTS = [
    "Buy an apartment",
    "Buy a house",
    "Buy a plot",
    "Rent a property",
    "Sell a property",
    "Invest",
    "Something else",
]
GENERAL_INTERESTS = ["Request a quote", "Book a consultation", "General question", "Something else"]
TIMELINES = [
    "As soon as possible",
    "Within 1 month",
    "Within 3 months",
    "Within 6 months",
    "Within a year",
    "Just exploring",
]


def create_default_records(db: Session, organization: Organization) -> None:
    pipeline = Pipeline(
        organization_id=organization.id, name="Sales Pipeline", is_default=True, position=1
    )
    db.add(pipeline)
    db.flush()
    for position, (name, kind, color) in enumerate(DEFAULT_STAGES, start=1):
        db.add(
            PipelineStage(
                organization_id=organization.id,
                pipeline_id=pipeline.id,
                name=name,
                kind=kind,
                color=color,
                position=position,
            )
        )
    real_estate = organization.industry == "Real Estate"
    db.add(
        PublicForm(
            organization_id=organization.id,
            slug=organization.slug,
            headline=f"Get in touch with {organization.name}",
            title="Tell us what you’re looking for",  # noqa: RUF001 - typographic apostrophe on purpose
            intro=(
                "An agent will get back to you within one business day."
                if real_estate
                else "Our team will get back to you within one business day."
            ),
            interest_options=REAL_ESTATE_INTERESTS if real_estate else GENERAL_INTERESTS,
            timeline_options=TIMELINES,
            consent_text=f"{organization.name} may contact me about this inquiry.",
            success_message=(
                "Thank you for contacting us. Your inquiry has been received, "
                "and our team will get back to you shortly."
            ),
            reference_prefix=reference_prefix(organization.name),
        )
    )
