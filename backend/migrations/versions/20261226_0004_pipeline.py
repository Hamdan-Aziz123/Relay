"""Phase 4: CRM pipeline board.

- leads.version: a counter that goes up on every stage move. The board sends
  the version it saw; if someone else moved the lead meanwhile, the numbers
  differ and the move is refused (409) instead of silently overwriting.
- leads.position: order of cards inside a column when sorting manually
  ("fractional index": a card dropped between 1.0 and 2.0 gets 1.5).
- leads.lost_details: the optional free-text explanation next to the lost reason.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-26
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE_SQL = r"""
ALTER TABLE leads
    ADD COLUMN version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
    ADD COLUMN position double precision NOT NULL DEFAULT 0,
    ADD COLUMN lost_details text CHECK (lost_details IS NULL OR char_length(lost_details) <= 500);

-- Existing leads: newest first inside each column (smaller position = higher up).
UPDATE leads SET position = -extract(epoch FROM created_at);

CREATE INDEX ix_leads_stage_position ON leads (stage_id, position);
"""

DOWNGRADE_SQL = r"""
DROP INDEX IF EXISTS ix_leads_stage_position;
ALTER TABLE leads
    DROP COLUMN IF EXISTS lost_details,
    DROP COLUMN IF EXISTS position,
    DROP COLUMN IF EXISTS version;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
