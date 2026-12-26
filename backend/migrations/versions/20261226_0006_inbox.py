"""Phase 6: conversations, messages, email drafts, approvals and outbound emails.

- conversations: one email thread per lead (more can exist later).
- messages: inbound (customer), outbound (sent by Relay), internal_note (team only).
- email_drafts: AI or hand-written replies; status shows where each one is.
- approvals: who approved or rejected which draft, and why.
- outbound_emails: one row per email that leaves Relay, with a UNIQUE
  idempotency key, so a retried job can never send the same email twice.
- ai_agent_configs gets the Communication Style and Approval settings.

Existing leads get a conversation built from their inquiries (back-fill).

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-26
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE_SQL = r"""
ALTER TABLE ai_agent_configs
    ADD COLUMN email_signature        text NOT NULL DEFAULT '' CHECK (char_length(email_signature) <= 500),
    ADD COLUMN response_length        text NOT NULL DEFAULT 'medium'
                                      CHECK (response_length IN ('short', 'medium', 'detailed')),
    ADD COLUMN require_email_approval boolean NOT NULL DEFAULT true,
    ADD COLUMN agents_can_self_approve boolean NOT NULL DEFAULT false,
    ADD COLUMN analyze_sentiment      boolean NOT NULL DEFAULT true;

CREATE TABLE conversations (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id     uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    lead_id             uuid NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    subject             text NOT NULL CHECK (char_length(subject) BETWEEN 1 AND 300),
    channel             text NOT NULL DEFAULT 'email' CHECK (channel IN ('email', 'form', 'manual')),
    status              text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed', 'archived')),
    last_message_at     timestamptz NOT NULL DEFAULT now(),
    last_message_preview text,
    unread_count        integer NOT NULL DEFAULT 0 CHECK (unread_count >= 0),
    needs_response      boolean NOT NULL DEFAULT false,
    sentiment_latest    text CHECK (sentiment_latest IN ('positive', 'neutral', 'negative')),
    summary             jsonb,
    summary_updated_at  timestamptz,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_conversations_org_last ON conversations (organization_id, last_message_at DESC);
CREATE INDEX ix_conversations_lead ON conversations (lead_id);

CREATE TABLE messages (
    id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id      uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    conversation_id      uuid NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    direction            text NOT NULL CHECK (direction IN ('inbound', 'outbound', 'internal_note')),
    author_membership_id uuid REFERENCES organization_memberships(id) ON DELETE SET NULL,
    from_address         text,
    to_address           text,
    subject              text,
    body_text            text NOT NULL CHECK (char_length(body_text) BETWEEN 1 AND 20000),
    sentiment            text CHECK (sentiment IN ('positive', 'neutral', 'negative')),
    sentiment_confidence numeric(3, 2),
    email_message_id     text,
    in_reply_to          text,
    inquiry_id           uuid REFERENCES inquiries(id) ON DELETE SET NULL,
    delivery_status      text CHECK (delivery_status IN ('sent', 'failed')),
    sent_at              timestamptz,
    created_at           timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_messages_conversation ON messages (conversation_id, created_at);
CREATE UNIQUE INDEX uq_messages_email_message_id ON messages (organization_id, email_message_id)
    WHERE email_message_id IS NOT NULL;
CREATE UNIQUE INDEX uq_messages_inquiry ON messages (inquiry_id) WHERE inquiry_id IS NOT NULL;

CREATE TABLE email_drafts (
    id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id      uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    conversation_id      uuid NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    lead_id              uuid NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    ai_task_id           uuid REFERENCES ai_tasks(id) ON DELETE SET NULL,
    source               text NOT NULL DEFAULT 'ai' CHECK (source IN ('ai', 'manual')),
    version              integer NOT NULL DEFAULT 1,
    subject              text NOT NULL DEFAULT '' CHECK (char_length(subject) <= 300),
    body                 text NOT NULL DEFAULT '' CHECK (char_length(body) <= 20000),
    status               text NOT NULL DEFAULT 'generating' CHECK (status IN (
                             'generating', 'draft', 'submitted', 'approved', 'rejected',
                             'withdrawn', 'sending', 'sent', 'failed')),
    instructions         text CHECK (instructions IS NULL OR char_length(instructions) <= 500),
    assumptions          jsonb NOT NULL DEFAULT '[]'::jsonb,
    needs_info           jsonb NOT NULL DEFAULT '[]'::jsonb,
    edited               boolean NOT NULL DEFAULT false,
    error_message        text,
    created_by_membership_id uuid REFERENCES organization_memberships(id) ON DELETE SET NULL,
    submitted_at         timestamptz,
    sent_message_id      uuid REFERENCES messages(id) ON DELETE SET NULL,
    created_at           timestamptz NOT NULL DEFAULT now(),
    updated_at           timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_email_drafts_conversation ON email_drafts (conversation_id, created_at DESC);
-- One draft in progress per conversation keeps the composer simple and safe.
CREATE UNIQUE INDEX uq_email_drafts_one_active ON email_drafts (conversation_id)
    WHERE status IN ('generating', 'draft', 'submitted', 'approved', 'sending');

CREATE TABLE approvals (
    id                        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id           uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    draft_id                  uuid NOT NULL REFERENCES email_drafts(id) ON DELETE CASCADE,
    draft_version             integer NOT NULL,
    requested_by_membership_id uuid REFERENCES organization_memberships(id) ON DELETE SET NULL,
    decided_by_membership_id  uuid REFERENCES organization_memberships(id) ON DELETE SET NULL,
    decision                  text NOT NULL CHECK (decision IN ('approved', 'rejected', 'not_required')),
    comment                   text CHECK (comment IS NULL OR char_length(comment) <= 500),
    decided_at                timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_approvals_draft ON approvals (draft_id, decided_at DESC);

CREATE TABLE outbound_emails (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id  uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    draft_id         uuid NOT NULL REFERENCES email_drafts(id) ON DELETE CASCADE,
    idempotency_key  text NOT NULL UNIQUE,
    message_id       text NOT NULL,
    to_address       text NOT NULL,
    status           text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'sending', 'sent', 'failed')),
    attempts         integer NOT NULL DEFAULT 0,
    last_error       text CHECK (last_error IS NULL OR char_length(last_error) <= 500),
    provider         text NOT NULL DEFAULT 'smtp',
    sent_at          timestamptz,
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now()
);

CREATE TRIGGER trg_conversations_updated_at BEFORE UPDATE ON conversations
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_email_drafts_updated_at BEFORE UPDATE ON email_drafts
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_outbound_emails_updated_at BEFORE UPDATE ON outbound_emails
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- Back-fill: one conversation per existing lead that has inquiries with a message.
INSERT INTO conversations (organization_id, lead_id, subject, channel, last_message_at,
                           last_message_preview, unread_count, needs_response)
SELECT l.organization_id, l.id,
       left(COALESCE(NULLIF(l.interest, ''), 'Inquiry from ' || l.full_name), 300),
       'form', max(i.created_at), left(max(i.message), 140), count(*), true
FROM leads l JOIN inquiries i ON i.lead_id = l.id
WHERE i.message IS NOT NULL AND btrim(i.message) <> ''
GROUP BY l.organization_id, l.id, l.interest, l.full_name;

INSERT INTO messages (organization_id, conversation_id, direction, from_address, subject,
                      body_text, inquiry_id, created_at)
SELECT i.organization_id, c.id, 'inbound', i.email,
       left(COALESCE(NULLIF(i.interest, ''), 'Website inquiry'), 300),
       left(i.message, 20000), i.id, i.created_at
FROM inquiries i JOIN conversations c ON c.lead_id = i.lead_id
WHERE i.message IS NOT NULL AND btrim(i.message) <> '';

DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['conversations', 'messages', 'email_drafts', 'approvals', 'outbound_emails'] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format(
            'CREATE POLICY tenant_isolation ON %I '
            'USING (app_rls_bypass() OR organization_id = app_current_org()) '
            'WITH CHECK (app_rls_bypass() OR organization_id = app_current_org())', t);
    END LOOP;
END $$;

-- Sent messages and approval decisions are history.
REVOKE DELETE ON messages FROM relay_app;
REVOKE UPDATE, DELETE ON approvals FROM relay_app;
"""

DOWNGRADE_SQL = r"""
DROP TABLE IF EXISTS outbound_emails;
DROP TABLE IF EXISTS approvals;
DROP TABLE IF EXISTS email_drafts;
DROP TABLE IF EXISTS messages;
DROP TABLE IF EXISTS conversations;
ALTER TABLE ai_agent_configs
    DROP COLUMN IF EXISTS email_signature,
    DROP COLUMN IF EXISTS response_length,
    DROP COLUMN IF EXISTS require_email_approval,
    DROP COLUMN IF EXISTS agents_can_self_approve,
    DROP COLUMN IF EXISTS analyze_sentiment;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
