"""Phase 7: calendar settings, meetings, reminders and meeting history.

The important line is the EXCLUDE constraint on meetings: PostgreSQL itself
refuses two active meetings for the same host whose blocked times overlap,
even when two requests arrive at the same moment. The app checks first to give
a friendly message, but the database is the final guard.

`blocked_until` = end time + the organization's buffer, stored on each meeting
(an exclusion constraint may only use fixed, "immutable" expressions).

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-26
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE_SQL = r"""
-- Lets an exclusion constraint compare uuids (=) together with time ranges (&&).
CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TABLE calendar_settings (
    id                       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id          uuid NOT NULL UNIQUE REFERENCES organizations(id) ON DELETE CASCADE,
    work_days                jsonb NOT NULL DEFAULT '[1, 2, 3, 4, 5, 6]'::jsonb,  -- ISO: 1 = Monday
    work_start               time NOT NULL DEFAULT '09:00',
    work_end                 time NOT NULL DEFAULT '19:00',
    buffer_minutes           integer NOT NULL DEFAULT 15 CHECK (buffer_minutes BETWEEN 0 AND 120),
    default_duration_minutes integer NOT NULL DEFAULT 60 CHECK (default_duration_minutes BETWEEN 15 AND 480),
    customer_reminder_hours  integer NOT NULL DEFAULT 24 CHECK (customer_reminder_hours BETWEEN 0 AND 168),
    host_reminder_minutes    integer NOT NULL DEFAULT 30 CHECK (host_reminder_minutes BETWEEN 0 AND 1440),
    send_customer_emails     boolean NOT NULL DEFAULT true,
    created_at               timestamptz NOT NULL DEFAULT now(),
    updated_at               timestamptz NOT NULL DEFAULT now(),
    CHECK (work_end > work_start)
);

CREATE TABLE meetings (
    id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id      uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    lead_id              uuid REFERENCES leads(id) ON DELETE CASCADE,
    host_membership_id   uuid NOT NULL REFERENCES organization_memberships(id) ON DELETE CASCADE,
    created_by_membership_id uuid REFERENCES organization_memberships(id) ON DELETE SET NULL,
    title                text NOT NULL CHECK (char_length(btrim(title)) BETWEEN 1 AND 160),
    description          text CHECK (description IS NULL OR char_length(description) <= 5000),
    type                 text NOT NULL CHECK (type IN ('site_visit', 'call', 'proposal', 'internal')),
    location             text CHECK (location IS NULL OR char_length(location) <= 300),
    starts_at            timestamptz NOT NULL,
    ends_at              timestamptz NOT NULL,
    blocked_until        timestamptz NOT NULL,
    timezone             text NOT NULL DEFAULT 'Asia/Karachi',
    status               text NOT NULL DEFAULT 'confirmed'
                         CHECK (status IN ('pending', 'confirmed', 'rescheduled', 'cancelled', 'completed')),
    cancel_reason        text CHECK (cancel_reason IS NULL OR char_length(cancel_reason) <= 500),
    sequence             integer NOT NULL DEFAULT 0,   -- bumped on every change (calendar apps use it)
    outside_hours        boolean NOT NULL DEFAULT false,
    created_at           timestamptz NOT NULL DEFAULT now(),
    updated_at           timestamptz NOT NULL DEFAULT now(),
    CHECK (ends_at > starts_at),
    CHECK (blocked_until >= ends_at),
    CHECK (ends_at - starts_at <= interval '12 hours'),
    CONSTRAINT meetings_no_double_booking EXCLUDE USING gist (
        host_membership_id WITH =,
        tstzrange(starts_at, blocked_until, '[)') WITH &&
    ) WHERE (status <> 'cancelled')
);
CREATE INDEX ix_meetings_org_time ON meetings (organization_id, starts_at);
CREATE INDEX ix_meetings_lead ON meetings (lead_id, starts_at);

CREATE TABLE meeting_reminders (
    id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id         uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    meeting_id              uuid NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    kind                    text NOT NULL CHECK (kind IN ('customer_email', 'host_in_app')),
    recipient               text NOT NULL,
    send_at                 timestamptz NOT NULL,
    status                  text NOT NULL DEFAULT 'pending'
                            CHECK (status IN ('pending', 'sent', 'cancelled', 'failed')),
    sent_at                 timestamptz,
    created_at              timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_meeting_reminders_due ON meeting_reminders (send_at) WHERE status = 'pending';

CREATE TABLE meeting_history (
    id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id      uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    meeting_id           uuid NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    action               text NOT NULL,
    actor_membership_id  uuid REFERENCES organization_memberships(id) ON DELETE SET NULL,
    details              jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at           timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_meeting_history_meeting ON meeting_history (meeting_id, created_at);

CREATE TRIGGER trg_calendar_settings_updated_at BEFORE UPDATE ON calendar_settings
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_meetings_updated_at BEFORE UPDATE ON meetings
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['calendar_settings', 'meetings', 'meeting_reminders', 'meeting_history'] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format(
            'CREATE POLICY tenant_isolation ON %I '
            'USING (app_rls_bypass() OR organization_id = app_current_org()) '
            'WITH CHECK (app_rls_bypass() OR organization_id = app_current_org())', t);
    END LOOP;
END $$;

REVOKE UPDATE, DELETE ON meeting_history FROM relay_app;
"""

DOWNGRADE_SQL = r"""
DROP TABLE IF EXISTS meeting_history;
DROP TABLE IF EXISTS meeting_reminders;
DROP TABLE IF EXISTS meetings;
DROP TABLE IF EXISTS calendar_settings;
-- btree_gist is left installed: harmless, and other objects may use it.
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
