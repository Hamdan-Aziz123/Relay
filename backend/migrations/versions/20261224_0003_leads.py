"""Phase 3: pipelines, leads, inquiries, activities, notes, events (outbox),
notifications, public inquiry forms and per-organization counters.

Plain SQL, like 0002. Every table has organization_id and the same row-level
security policy. Inquiries and activities are history: the app role may add
them but never change or delete them.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-24
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE_SQL = r"""
-- Trigram search (fast "contains" search on names, emails, companies).
CREATE EXTENSION IF NOT EXISTS pg_trgm;

ALTER TABLE organizations
    ADD COLUMN default_phone_region char(2) NOT NULL DEFAULT 'PK'
        CHECK (default_phone_region ~ '^[A-Z]{2}$');

-- ---------------------------------------------------------------- pipelines
CREATE TABLE pipelines (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id  uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name             text NOT NULL CHECK (char_length(btrim(name)) BETWEEN 1 AND 80),
    is_default       boolean NOT NULL DEFAULT false,
    position         integer NOT NULL DEFAULT 0,
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_pipelines_one_default ON pipelines (organization_id) WHERE is_default;
CREATE TRIGGER trg_pipelines_updated_at BEFORE UPDATE ON pipelines
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- kind: open stages, or the two terminal kinds (won / lost) — decision D7.
CREATE TABLE pipeline_stages (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id  uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    pipeline_id      uuid NOT NULL REFERENCES pipelines(id) ON DELETE CASCADE,
    name             text NOT NULL CHECK (char_length(btrim(name)) BETWEEN 1 AND 40),
    kind             text NOT NULL DEFAULT 'open' CHECK (kind IN ('open', 'won', 'lost')),
    color            text NOT NULL DEFAULT 'blue'
                     CHECK (color IN ('blue', 'violet', 'cyan', 'amber', 'green', 'slate', 'red', 'teal')),
    position         integer NOT NULL,
    created_at       timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_pipeline_stages_position UNIQUE (pipeline_id, position) DEFERRABLE INITIALLY DEFERRED
);
CREATE INDEX ix_pipeline_stages_pipeline ON pipeline_stages (pipeline_id);

-- ---------------------------------------------------------------- leads
CREATE TABLE leads (
    id                         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id            uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    pipeline_id                uuid NOT NULL REFERENCES pipelines(id) ON DELETE RESTRICT,
    stage_id                   uuid NOT NULL REFERENCES pipeline_stages(id) ON DELETE RESTRICT,
    owner_membership_id        uuid REFERENCES organization_memberships(id) ON DELETE SET NULL,
    created_by_membership_id   uuid REFERENCES organization_memberships(id) ON DELETE SET NULL,
    first_name                 text NOT NULL CHECK (char_length(btrim(first_name)) BETWEEN 1 AND 80),
    last_name                  text CHECK (last_name IS NULL OR char_length(last_name) <= 80),
    full_name                  text GENERATED ALWAYS AS (btrim(first_name || ' ' || coalesce(last_name, ''))) STORED,
    email                      text CHECK (email IS NULL OR char_length(email) <= 254),
    email_normalized           text CHECK (email_normalized IS NULL OR email_normalized = lower(email_normalized)),
    phone                      text CHECK (phone IS NULL OR char_length(phone) <= 40),
    phone_e164                 text CHECK (phone_e164 IS NULL OR phone_e164 ~ '^\+[1-9][0-9]{6,14}$'),
    company_name               text CHECK (company_name IS NULL OR char_length(company_name) <= 120),
    source                     text NOT NULL DEFAULT 'manual' CHECK (source IN
                               ('website_form', 'manual', 'referral', 'email', 'social_media', 'campaign',
                                'phone_call', 'import', 'other')),
    location                   text CHECK (location IS NULL OR char_length(location) <= 120),
    interest                   text CHECK (interest IS NULL OR char_length(interest) <= 120),
    budget_amount              numeric(16, 2) CHECK (budget_amount IS NULL OR budget_amount >= 0),
    budget_currency            char(3) NOT NULL DEFAULT 'PKR',
    budget_text                text CHECK (budget_text IS NULL OR char_length(budget_text) <= 60),
    timeline_text              text CHECK (timeline_text IS NULL OR char_length(timeline_text) <= 60),
    requirements               text CHECK (requirements IS NULL OR char_length(requirements) <= 5000),
    deal_value                 numeric(16, 2) CHECK (deal_value IS NULL OR deal_value >= 0),
    priority                   text CHECK (priority IS NULL OR priority IN ('low', 'medium', 'high')),
    score                      integer CHECK (score IS NULL OR score BETWEEN 0 AND 100),
    qualification_status       text NOT NULL DEFAULT 'not_started' CHECK (qualification_status IN
                               ('not_started', 'pending', 'processing', 'completed', 'needs_review', 'failed')),
    possible_duplicate_of_id   uuid REFERENCES leads(id) ON DELETE SET NULL,
    next_follow_up_at          timestamptz,
    next_follow_up_note        text CHECK (next_follow_up_note IS NULL OR char_length(next_follow_up_note) <= 200),
    lost_reason                text CHECK (lost_reason IS NULL OR char_length(lost_reason) <= 300),
    archived_at                timestamptz,
    last_activity_at           timestamptz NOT NULL DEFAULT now(),
    last_activity_summary      text,
    last_contacted_at          timestamptz,
    created_at                 timestamptz NOT NULL DEFAULT now(),
    updated_at                 timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_leads_contact CHECK (email_normalized IS NOT NULL OR phone_e164 IS NOT NULL OR phone IS NOT NULL)
);
-- Deduplication guarantee: one lead per email per organization, enforced by
-- PostgreSQL even if two requests race (see services/deduplication_service.py).
CREATE UNIQUE INDEX uq_leads_org_email ON leads (organization_id, email_normalized)
    WHERE email_normalized IS NOT NULL;
CREATE INDEX ix_leads_org_phone ON leads (organization_id, phone_e164) WHERE phone_e164 IS NOT NULL;
CREATE INDEX ix_leads_org_created ON leads (organization_id, created_at DESC);
CREATE INDEX ix_leads_org_activity ON leads (organization_id, last_activity_at DESC);
CREATE INDEX ix_leads_org_owner ON leads (organization_id, owner_membership_id);
CREATE INDEX ix_leads_org_stage ON leads (organization_id, stage_id);
-- Speeds up "contains" search on big lists (the list query lowercases the same text).
CREATE INDEX ix_leads_search ON leads USING gin
    (lower(full_name || ' ' || coalesce(email_normalized, '') || ' ' || coalesce(company_name, '') || ' ' || coalesce(phone, '')) gin_trgm_ops);
CREATE TRIGGER trg_leads_updated_at BEFORE UPDATE ON leads
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- ---------------------------------------------------------------- inquiries
-- Every message a customer sent, exactly as received. Never edited or deleted
-- by the app (permissions below), so the original wording is always available.
CREATE TABLE inquiries (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id  uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    lead_id          uuid NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    reference_code   text NOT NULL,
    source           text NOT NULL,
    submission_id    uuid,
    full_name        text,
    email            text,
    phone            text,
    company_name     text,
    interest         text,
    budget_text      text,
    location         text,
    timeline_text    text,
    message          text,
    consent          boolean NOT NULL DEFAULT false,
    matched_by       text NOT NULL CHECK (matched_by IN ('email', 'phone', 'none')),
    raw_payload      jsonb NOT NULL DEFAULT '{}'::jsonb,
    ip_hash          text,
    user_agent       text,
    created_by_membership_id uuid REFERENCES organization_memberships(id) ON DELETE SET NULL,
    created_at       timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_inquiries_reference UNIQUE (organization_id, reference_code)
);
-- Idempotency: the same form submission (double click, retry) is stored once.
CREATE UNIQUE INDEX uq_inquiries_submission ON inquiries (organization_id, submission_id)
    WHERE submission_id IS NOT NULL;
CREATE INDEX ix_inquiries_lead ON inquiries (lead_id, created_at DESC);

-- ---------------------------------------------------------------- activity timeline
CREATE TABLE activities (
    id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id      uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    lead_id              uuid NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    actor_type           text NOT NULL CHECK (actor_type IN ('user', 'system', 'ai', 'customer')),
    actor_membership_id  uuid REFERENCES organization_memberships(id) ON DELETE SET NULL,
    type                 text NOT NULL,
    summary              text NOT NULL,
    details              jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at           timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_activities_lead ON activities (lead_id, created_at DESC);

-- ---------------------------------------------------------------- notes
CREATE TABLE notes (
    id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id       uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    lead_id               uuid NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    author_membership_id  uuid REFERENCES organization_memberships(id) ON DELETE SET NULL,
    body                  text NOT NULL CHECK (char_length(btrim(body)) BETWEEN 1 AND 5000),
    created_at            timestamptz NOT NULL DEFAULT now(),
    updated_at            timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_notes_lead ON notes (lead_id, created_at DESC);
CREATE TRIGGER trg_notes_updated_at BEFORE UPDATE ON notes
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- ---------------------------------------------------------------- events (outbox)
-- "Something happened" records written in the same transaction as the change.
-- Phase 5's dispatcher reads undispatched rows and starts automations.
CREATE TABLE events (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id  uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    type             text NOT NULL,
    payload          jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at       timestamptz NOT NULL DEFAULT now(),
    dispatched_at    timestamptz,
    attempts         integer NOT NULL DEFAULT 0
);
CREATE INDEX ix_events_undispatched ON events (created_at) WHERE dispatched_at IS NULL;

-- ---------------------------------------------------------------- notifications
CREATE TABLE notifications (
    id                       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id          uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    recipient_membership_id  uuid NOT NULL REFERENCES organization_memberships(id) ON DELETE CASCADE,
    type                     text NOT NULL,
    title                    text NOT NULL,
    body                     text,
    link                     text,
    read_at                  timestamptz,
    created_at               timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_notifications_recipient ON notifications (recipient_membership_id, created_at DESC);

-- ---------------------------------------------------------------- public inquiry forms
CREATE TABLE public_forms (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id   uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    slug              text NOT NULL CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$' AND char_length(slug) <= 60),
    is_active         boolean NOT NULL DEFAULT true,
    headline          text NOT NULL,
    title             text NOT NULL,
    intro             text NOT NULL,
    interest_options  jsonb NOT NULL DEFAULT '[]'::jsonb,
    timeline_options  jsonb NOT NULL DEFAULT '[]'::jsonb,
    consent_text      text NOT NULL,
    success_message   text NOT NULL,
    reference_prefix  text NOT NULL CHECK (reference_prefix ~ '^[A-Z]{2,4}$'),
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_public_forms_slug UNIQUE (slug)
);
CREATE INDEX ix_public_forms_org ON public_forms (organization_id);
CREATE TRIGGER trg_public_forms_updated_at BEFORE UPDATE ON public_forms
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- ---------------------------------------------------------------- counters
-- Gapless-enough per-organization numbers, e.g. inquiry references SR-2026-1293.
CREATE TABLE organization_counters (
    organization_id  uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    key              text NOT NULL,
    value            bigint NOT NULL DEFAULT 0,
    PRIMARY KEY (organization_id, key)
);

-- ---------------------------------------------------------------- defaults for existing organizations
-- Organizations created in Phase 2 get the same starter pipeline and form that
-- new organizations get from services/pipeline_defaults.py.
INSERT INTO pipelines (organization_id, name, is_default, position)
SELECT o.id, 'Sales Pipeline', true, 1 FROM organizations o;

INSERT INTO pipeline_stages (organization_id, pipeline_id, name, kind, color, position)
SELECT p.organization_id, p.id, s.name, s.kind, s.color, s.position
FROM pipelines p
CROSS JOIN (VALUES
    ('New', 'open', 'blue', 1), ('Qualified', 'open', 'violet', 2), ('Contacted', 'open', 'cyan', 3),
    ('Proposal', 'open', 'amber', 4), ('Won', 'won', 'green', 5), ('Lost', 'lost', 'slate', 6)
) AS s(name, kind, color, position);

INSERT INTO public_forms (organization_id, slug, headline, title, intro, interest_options,
                          timeline_options, consent_text, success_message, reference_prefix)
SELECT o.id, o.slug,
       'Get in touch with ' || o.name,
       'Tell us what you’re looking for',
       'An agent will get back to you within one business day.',
       '["Buy an apartment", "Buy a house", "Buy a plot", "Rent a property", "Sell a property", "Invest", "Something else"]'::jsonb,
       '["As soon as possible", "Within 1 month", "Within 3 months", "Within 6 months", "Within a year", "Just exploring"]'::jsonb,
       o.name || ' may contact me about this inquiry.',
       'Thank you for contacting us. Your inquiry has been received, and our team will get back to you shortly.',
       COALESCE(NULLIF(upper(left(regexp_replace(initcap(o.name), '[^A-Z]', '', 'g'), 3)), ''), 'RL')
         || CASE WHEN char_length(regexp_replace(initcap(o.name), '[^A-Z]', '', 'g')) = 1 THEN 'X' ELSE '' END
FROM organizations o;

-- ---------------------------------------------------------------- row-level security
DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY[
        'pipelines', 'pipeline_stages', 'leads', 'inquiries', 'activities', 'notes',
        'events', 'notifications', 'public_forms', 'organization_counters'
    ] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format(
            'CREATE POLICY tenant_isolation ON %I '
            'USING (app_rls_bypass() OR organization_id = app_current_org()) '
            'WITH CHECK (app_rls_bypass() OR organization_id = app_current_org())', t);
    END LOOP;
END $$;

-- History is append-only for the app.
REVOKE UPDATE, DELETE ON inquiries FROM relay_app;
REVOKE UPDATE, DELETE ON activities FROM relay_app;
"""

DOWNGRADE_SQL = r"""
DROP TABLE IF EXISTS organization_counters;
DROP TABLE IF EXISTS public_forms;
DROP TABLE IF EXISTS notifications;
DROP TABLE IF EXISTS events;
DROP TABLE IF EXISTS notes;
DROP TABLE IF EXISTS activities;
DROP TABLE IF EXISTS inquiries;
DROP TABLE IF EXISTS leads;
DROP TABLE IF EXISTS pipeline_stages;
DROP TABLE IF EXISTS pipelines;
ALTER TABLE organizations DROP COLUMN IF EXISTS default_phone_region;
-- pg_trgm is left installed: other databases objects may use it, and it is harmless.
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
