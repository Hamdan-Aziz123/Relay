"""Phase 8: workflow automation engine.

- workflows: the automation itself. `draft_definition` is what the builder edits;
  nothing runs from it until it is activated.
- workflow_versions: a frozen copy of the definition, made on every activation.
- workflow_runs: one execution for one lead. The definition is copied into the
  run, so editing a workflow never changes a run that already started.
- workflow_step_runs: one row per node the run reached. UNIQUE (run_id, node_id)
  and a unique idempotency key mean a step can never be created twice.
- assignment_groups: saved lists of members for round-robin assignment.
- organizations.dev_flags: development-only switches ("simulate email outage").

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-26
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE_SQL = r"""
ALTER TABLE organizations ADD COLUMN dev_flags jsonb NOT NULL DEFAULT '{}'::jsonb;

CREATE TABLE assignment_groups (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id  uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name             text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 80),
    member_ids       jsonb NOT NULL DEFAULT '[]'::jsonb,
    next_index       integer NOT NULL DEFAULT 0 CHECK (next_index >= 0),
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_assignment_groups_name ON assignment_groups (organization_id, lower(name));

CREATE TABLE workflows (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id     uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name                text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 120),
    description         text CHECK (description IS NULL OR char_length(description) <= 500),
    status              text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'active', 'paused')),
    trigger_type        text,
    draft_definition    jsonb NOT NULL DEFAULT '{"nodes": [], "edges": []}'::jsonb,
    revision            integer NOT NULL DEFAULT 1,
    current_version_id  uuid,
    template_key        text,
    created_by_membership_id uuid REFERENCES organization_memberships(id) ON DELETE SET NULL,
    updated_by_membership_id uuid REFERENCES organization_memberships(id) ON DELETE SET NULL,
    activated_at        timestamptz,
    last_scheduled_for  timestamptz,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_workflows_org_status ON workflows (organization_id, status);
CREATE INDEX ix_workflows_active_trigger ON workflows (trigger_type) WHERE status = 'active';

CREATE TABLE workflow_versions (
    id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id      uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    workflow_id          uuid NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    version              integer NOT NULL CHECK (version >= 1),
    definition           jsonb NOT NULL,
    published_by_membership_id uuid REFERENCES organization_memberships(id) ON DELETE SET NULL,
    created_at           timestamptz NOT NULL DEFAULT now(),
    UNIQUE (workflow_id, version)
);
ALTER TABLE workflows ADD CONSTRAINT fk_workflows_current_version
    FOREIGN KEY (current_version_id) REFERENCES workflow_versions(id) ON DELETE SET NULL;

CREATE TABLE workflow_runs (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id  uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    workflow_id      uuid NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    version_id       uuid REFERENCES workflow_versions(id) ON DELETE SET NULL,
    version_number   integer,
    definition       jsonb NOT NULL,
    lead_id          uuid REFERENCES leads(id) ON DELETE SET NULL,
    trigger_type     text NOT NULL,
    trigger_key      text,
    trigger_event_id uuid,
    trigger_payload  jsonb NOT NULL DEFAULT '{}'::jsonb,
    status           text NOT NULL DEFAULT 'running' CHECK (status IN (
                         'running', 'waiting_for_approval', 'completed', 'failed', 'cancelled')),
    is_test          boolean NOT NULL DEFAULT false,
    error_summary    text,
    started_by_membership_id uuid REFERENCES organization_memberships(id) ON DELETE SET NULL,
    started_at       timestamptz NOT NULL DEFAULT now(),
    finished_at      timestamptz,
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_workflow_runs_workflow ON workflow_runs (workflow_id, started_at DESC);
CREATE INDEX ix_workflow_runs_org_status ON workflow_runs (organization_id, status, started_at DESC);
CREATE INDEX ix_workflow_runs_lead ON workflow_runs (lead_id);
-- The same event (or the same scheduled slot) starts a workflow at most once per lead.
CREATE UNIQUE INDEX uq_workflow_runs_trigger ON workflow_runs (workflow_id, lead_id, trigger_key)
    NULLS NOT DISTINCT
    WHERE NOT is_test AND trigger_key IS NOT NULL;

CREATE TABLE workflow_step_runs (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id   uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    run_id            uuid NOT NULL REFERENCES workflow_runs(id) ON DELETE CASCADE,
    node_id           text NOT NULL,
    node_type         text NOT NULL,
    label             text NOT NULL DEFAULT '',
    status            text NOT NULL DEFAULT 'pending' CHECK (status IN (
                          'pending', 'running', 'waiting', 'completed', 'failed', 'skipped', 'cancelled')),
    attempt           integer NOT NULL DEFAULT 0,
    max_attempts      integer NOT NULL DEFAULT 3,
    run_at            timestamptz NOT NULL DEFAULT now(),
    input             jsonb NOT NULL DEFAULT '{}'::jsonb,
    output            jsonb NOT NULL DEFAULT '{}'::jsonb,
    state             jsonb NOT NULL DEFAULT '{}'::jsonb,
    output_handle     text,
    error_code        text,
    error_message     text CHECK (error_message IS NULL OR char_length(error_message) <= 1000),
    technical_details text CHECK (technical_details IS NULL OR char_length(technical_details) <= 8000),
    attempt_log       jsonb NOT NULL DEFAULT '[]'::jsonb,
    idempotency_key   text NOT NULL UNIQUE,
    started_at        timestamptz,
    finished_at       timestamptz,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now(),
    UNIQUE (run_id, node_id)
);
CREATE INDEX ix_workflow_step_runs_due ON workflow_step_runs (run_at)
    WHERE status IN ('pending', 'waiting');
CREATE INDEX ix_workflow_step_runs_run ON workflow_step_runs (run_id, created_at);

CREATE TRIGGER trg_assignment_groups_updated_at BEFORE UPDATE ON assignment_groups
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_workflows_updated_at BEFORE UPDATE ON workflows
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_workflow_runs_updated_at BEFORE UPDATE ON workflow_runs
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_workflow_step_runs_updated_at BEFORE UPDATE ON workflow_step_runs
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['assignment_groups', 'workflows', 'workflow_versions',
                             'workflow_runs', 'workflow_step_runs'] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format(
            'CREATE POLICY tenant_isolation ON %I '
            'USING (app_rls_bypass() OR organization_id = app_current_org()) '
            'WITH CHECK (app_rls_bypass() OR organization_id = app_current_org())', t);
    END LOOP;
END $$;

-- Published versions are history.
REVOKE UPDATE, DELETE ON workflow_versions FROM relay_app;
"""

DOWNGRADE_SQL = r"""
DROP TABLE IF EXISTS workflow_step_runs;
DROP TABLE IF EXISTS workflow_runs;
ALTER TABLE IF EXISTS workflows DROP CONSTRAINT IF EXISTS fk_workflows_current_version;
DROP TABLE IF EXISTS workflow_versions;
DROP TABLE IF EXISTS workflows;
DROP TABLE IF EXISTS assignment_groups;
ALTER TABLE organizations DROP COLUMN IF EXISTS dev_flags;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
