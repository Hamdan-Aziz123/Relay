"""Phase 10: CSV lead import, personal UI preferences, automatic summaries.

- lead_imports: one row per CSV upload. The file (max 2 MB) is kept in the row
  until the import finishes, then cleared. Rows are tenant data (RLS).
- organization_memberships.ui_prefs: personal page settings (for example which
  dashboard cards are hidden).
- ai_agent_configs.auto_summary_after: summarize a conversation automatically
  every N messages (0 = off, the default).

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-26
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE_SQL = r"""
CREATE TABLE lead_imports (
    id                       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id          uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    created_by_membership_id uuid REFERENCES organization_memberships(id) ON DELETE SET NULL,
    filename                 text NOT NULL,
    status                   text NOT NULL DEFAULT 'uploaded'
        CHECK (status IN ('uploaded', 'ready', 'importing', 'completed', 'failed', 'cancelled')),
    headers                  jsonb NOT NULL DEFAULT '[]'::jsonb,
    mapping                  jsonb NOT NULL DEFAULT '{}'::jsonb,
    options                  jsonb NOT NULL DEFAULT '{}'::jsonb,
    total_rows               integer NOT NULL DEFAULT 0,
    processed_rows           integer NOT NULL DEFAULT 0,
    created_count            integer NOT NULL DEFAULT 0,
    attached_count           integer NOT NULL DEFAULT 0,
    skipped_count            integer NOT NULL DEFAULT 0,
    errors                   jsonb NOT NULL DEFAULT '[]'::jsonb,
    file_data                bytea CHECK (file_data IS NULL OR octet_length(file_data) <= 2097152),
    created_at               timestamptz NOT NULL DEFAULT now(),
    started_at               timestamptz,
    finished_at              timestamptz,
    updated_at               timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER trg_lead_imports_updated_at BEFORE UPDATE ON lead_imports
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE INDEX ix_lead_imports_org_created ON lead_imports (organization_id, created_at DESC);
ALTER TABLE lead_imports ENABLE ROW LEVEL SECURITY;
ALTER TABLE lead_imports FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON lead_imports
    USING (app_rls_bypass() OR organization_id = app_current_org())
    WITH CHECK (app_rls_bypass() OR organization_id = app_current_org());

ALTER TABLE organization_memberships ADD COLUMN ui_prefs jsonb NOT NULL DEFAULT '{}'::jsonb;

ALTER TABLE ai_agent_configs ADD COLUMN auto_summary_after integer NOT NULL DEFAULT 0
    CHECK (auto_summary_after BETWEEN 0 AND 50);
"""

DOWNGRADE_SQL = r"""
ALTER TABLE ai_agent_configs DROP COLUMN IF EXISTS auto_summary_after;
ALTER TABLE organization_memberships DROP COLUMN IF EXISTS ui_prefs;
DROP TABLE IF EXISTS lead_imports;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
