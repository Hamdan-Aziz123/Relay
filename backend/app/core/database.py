"""Database connection (SQLAlchemy 2.0).

- `engine` holds a small pool of connections to PostgreSQL.
- `SessionLocal` creates a *session*: one unit of work. Changes made through a
  session are saved together when you `commit()`, or all thrown away on error.
- `Base` is the parent class of every table model.
- `get_db` gives each API request its own session and always closes it.

Two safety features live here (explained in docs/SECURITY.md):

1. Limited database role. Every new connection runs `SET ROLE relay_app`. That
   role can read and write rows but is *not* allowed to skip row-level security
   (RLS), unlike the owner account that runs migrations.

2. Tenant context. Before every transaction the session tells PostgreSQL which
   organization it is working for (`app.current_org`). RLS policies on tenant
   tables only show rows of that organization, so even a query that forgot its
   `WHERE organization_id = ...` cannot leak another company's data.
   See app/core/tenancy.py.

The naming convention makes constraint and index names predictable, which keeps
migrations readable and reversible.
"""

from collections.abc import Iterator
from datetime import datetime
from typing import Any, ClassVar

from sqlalchemy import DateTime, MetaData, create_engine, event, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import DeclarativeBase, Session, SessionTransaction, sessionmaker

from app.core.config import get_settings

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    # Every `datetime` column is "timestamp with time zone" (stored as UTC).
    type_annotation_map: ClassVar[dict[Any, Any]] = {datetime: DateTime(timezone=True)}


def make_engine(database_url: str | None = None) -> Engine:
    settings = get_settings()
    new_engine = create_engine(
        database_url or settings.database_url,
        pool_pre_ping=True,  # quietly replace connections that were dropped
        pool_size=5,
        max_overflow=5,
    )
    role = settings.db_app_role
    if role:

        @event.listens_for(new_engine, "connect")
        def _use_app_role(dbapi_connection: Any, _record: Any) -> None:
            # The role name was checked against [a-z0-9_] in Settings.
            cursor = dbapi_connection.cursor()
            cursor.execute(f"SET ROLE {role}")
            cursor.close()
            # Commit, or the pool's "rollback on return" would undo SET ROLE.
            dbapi_connection.commit()

    return new_engine


# Creating the engine does not connect yet; the first query does.
engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@event.listens_for(Session, "after_begin")
def _apply_tenant_context(
    session: Session, _transaction: SessionTransaction, connection: Connection
) -> None:
    """Tell PostgreSQL which organization this transaction works for.

    `set_config(..., true)` lasts until the end of the transaction only, so a
    pooled connection never carries one organization's context into the next
    request.
    """
    org_id = session.info.get("org_id")
    bypass = session.info.get("rls_bypass", False)
    connection.execute(
        text(
            "SELECT set_config('app.current_org', :org, true),"
            " set_config('app.rls_bypass', :bypass, true)"
        ),
        {"org": str(org_id) if org_id else "", "bypass": "on" if bypass else ""},
    )


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one database session per request."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
