"""Baseline: empty starting point for Relay's database history.

Applying it creates only Alembic's own `alembic_version` table, which records
which migrations have run. Real tables start in Phase 2 (0002).

Revision ID: 0001
Revises:
Create Date: 2026-12-23
"""

from collections.abc import Sequence

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
