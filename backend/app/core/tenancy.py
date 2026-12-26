"""Multi-tenancy: keeping each organization's data separate.

Relay stores every company ("organization", "tenant") in the same database.
Two layers keep them apart:

1. Application layer: every query on tenant data filters by
   `organization_id` (services take the organization from the signed-in user's
   membership, never from the request body).
2. Database layer (defence in depth): row-level security policies only return
   rows whose `organization_id` equals the `app.current_org` setting of the
   current transaction. `use_organization()` sets it.

`system_context()` switches the RLS check off for a few narrow, deliberate
cases where no organization is known yet, e.g. looking up an invitation by its
secret token. Code inside it must filter by hand.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

_SET_CONTEXT = text(
    "SELECT set_config('app.current_org', :org, true), set_config('app.rls_bypass', :bypass, true)"
)


def _apply(db: Session) -> None:
    """Apply the session's context to the transaction that is already open."""
    org_id = db.info.get("org_id")
    bypass = db.info.get("rls_bypass", False)
    db.execute(
        _SET_CONTEXT, {"org": str(org_id) if org_id else "", "bypass": "on" if bypass else ""}
    )


def use_organization(db: Session, organization_id: UUID | None) -> None:
    """Work for this organization from now on (this and later transactions)."""
    db.info["org_id"] = organization_id
    _apply(db)


def current_organization(db: Session) -> UUID | None:
    value = db.info.get("org_id")
    return value if isinstance(value, UUID) else None


@contextmanager
def system_context(db: Session) -> Iterator[None]:
    """Temporarily allow access to rows of any organization (use sparingly)."""
    previous = db.info.get("rls_bypass", False)
    db.info["rls_bypass"] = True
    _apply(db)
    try:
        yield
    finally:
        db.info["rls_bypass"] = previous
        if db.in_transaction():
            _apply(db)
