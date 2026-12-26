"""Phase 5: AI agent settings, AI task log and lead qualification history.

- ai_agent_configs: one row per organization (created on first use).
- ai_tasks: every AI job (queued → running → succeeded / needs_review / failed),
  so failures are visible and can be retried. Customer text is not stored here;
  only a hash of the input and a shortened copy of the model's answer.
- lead_qualifications: every qualification result, newest last (history kept).

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-26
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE_SQL = r"""
CREATE TABLE ai_agent_configs (
    id                          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id             uuid NOT NULL UNIQUE REFERENCES organizations(id) ON DELETE CASCADE,
    agent_name                  text NOT NULL DEFAULT 'Relay Assistant'
                                CHECK (char_length(agent_name) BETWEEN 1 AND 60),
    business_name               text NOT NULL CHECK (char_length(business_name) BETWEEN 1 AND 120),
    business_description        text NOT NULL DEFAULT '' CHECK (char_length(business_description) <= 1000),
    industry                    text NOT NULL DEFAULT 'real_estate',
    default_language            text NOT NULL DEFAULT 'en',
    business_services           jsonb NOT NULL DEFAULT '[]'::jsonb,
    qualification_instructions  text NOT NULL DEFAULT '' CHECK (char_length(qualification_instructions) <= 1500),
    required_fields             jsonb NOT NULL DEFAULT '["intent", "budget", "location", "timeline"]'::jsonb,
    scoring_weights             jsonb NOT NULL DEFAULT '{}'::jsonb,
    priority_rules              jsonb NOT NULL DEFAULT '{}'::jsonb,
    confidence_threshold        numeric(3, 2) NOT NULL DEFAULT 0.70
                                CHECK (confidence_threshold BETWEEN 0.30 AND 0.95),
    tone                        text NOT NULL DEFAULT 'professional',
    email_instructions          text NOT NULL DEFAULT '' CHECK (char_length(email_instructions) <= 1500),
    provider                    text NOT NULL DEFAULT 'ollama' CHECK (provider IN ('ollama', 'rules')),
    model                       text NOT NULL DEFAULT 'llama3.2:3b' CHECK (char_length(model) BETWEEN 1 AND 100),
    temperature                 numeric(3, 2) NOT NULL DEFAULT 0.10 CHECK (temperature BETWEEN 0 AND 1),
    timeout_s                   integer NOT NULL DEFAULT 90 CHECK (timeout_s BETWEEN 10 AND 300),
    auto_qualify_new_leads      boolean NOT NULL DEFAULT true,
    version                     integer NOT NULL DEFAULT 1,
    created_at                  timestamptz NOT NULL DEFAULT now(),
    updated_at                  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE ai_tasks (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id  uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    type             text NOT NULL CHECK (type IN ('qualification', 'draft', 'summary', 'sentiment', 'next_action')),
    entity_type      text NOT NULL,
    entity_id        uuid NOT NULL,
    status           text NOT NULL DEFAULT 'queued'
                     CHECK (status IN ('queued', 'running', 'succeeded', 'needs_review', 'failed')),
    trigger          text NOT NULL DEFAULT 'system',
    requested_by_membership_id uuid REFERENCES organization_memberships(id) ON DELETE SET NULL,
    attempts         integer NOT NULL DEFAULT 0,
    provider         text,
    model            text,
    prompt_version   text,
    input_hash       text,
    raw_output       text CHECK (raw_output IS NULL OR char_length(raw_output) <= 4000),
    parsed_output    jsonb,
    error_code       text,
    error_message    text CHECK (error_message IS NULL OR char_length(error_message) <= 500),
    duration_ms      integer,
    celery_task_id   text,
    queued_at        timestamptz NOT NULL DEFAULT now(),
    started_at       timestamptz,
    finished_at      timestamptz,
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_ai_tasks_entity ON ai_tasks (entity_id, created_at DESC);
CREATE INDEX ix_ai_tasks_org_created ON ai_tasks (organization_id, created_at DESC);
CREATE INDEX ix_ai_tasks_running ON ai_tasks (started_at) WHERE status = 'running';
-- At most one unfinished qualification per lead, so a double click or a
-- repeated event can't queue the same work twice.
CREATE UNIQUE INDEX uq_ai_tasks_one_open_per_entity
    ON ai_tasks (entity_id, type) WHERE status IN ('queued', 'running');

CREATE TABLE lead_qualifications (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id    uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    lead_id            uuid NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    ai_task_id         uuid REFERENCES ai_tasks(id) ON DELETE SET NULL,
    status             text NOT NULL CHECK (status IN ('completed', 'needs_review')),
    extracted          jsonb NOT NULL,
    field_confidences  jsonb NOT NULL DEFAULT '{}'::jsonb,
    confidence         numeric(3, 2) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    score              integer NOT NULL CHECK (score BETWEEN 0 AND 100),
    score_breakdown    jsonb NOT NULL,
    priority           text NOT NULL CHECK (priority IN ('low', 'medium', 'high')),
    summary            text NOT NULL DEFAULT '',
    missing_info       jsonb NOT NULL DEFAULT '[]'::jsonb,
    next_action        text,
    review_reasons     jsonb NOT NULL DEFAULT '[]'::jsonb,
    model              text,
    prompt_version     text,
    duration_ms        integer,
    created_at         timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_lead_qualifications_lead ON lead_qualifications (lead_id, created_at DESC);

CREATE TRIGGER trg_ai_agent_configs_updated_at BEFORE UPDATE ON ai_agent_configs
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_ai_tasks_updated_at BEFORE UPDATE ON ai_tasks
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['ai_agent_configs', 'ai_tasks', 'lead_qualifications'] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format(
            'CREATE POLICY tenant_isolation ON %I '
            'USING (app_rls_bypass() OR organization_id = app_current_org()) '
            'WITH CHECK (app_rls_bypass() OR organization_id = app_current_org())', t);
    END LOOP;
END $$;

-- Qualification results are history: the app may add them, never change them.
REVOKE UPDATE, DELETE ON lead_qualifications FROM relay_app;
"""

DOWNGRADE_SQL = r"""
DROP TABLE IF EXISTS lead_qualifications;
DROP TABLE IF EXISTS ai_tasks;
DROP TABLE IF EXISTS ai_agent_configs;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
