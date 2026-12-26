"""Phase 9: custom roles, notification preferences, uploads, dashboard support.

- roles.permissions: custom roles store their permission map here. System roles
  keep theirs in code (app/core/permissions.py). The app may now insert, edit
  and delete roles, but a trigger refuses any change to the four system roles.
- organization_memberships.notification_prefs / last_digest_at: per-person
  notification settings and the daily email digest.
- media: small images (organization logo, profile photo) stored in PostgreSQL,
  so no extra storage service or Docker volume is needed.
- leads.closed_at: when a lead was won or lost (the dashboard counts by it).
- organizations.deletion_requested_at: set while an organization is being deleted.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-26
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE_SQL = r"""
-- ---------------------------------------------------------------- custom roles
ALTER TABLE roles ADD COLUMN permissions jsonb NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE roles ADD COLUMN updated_at timestamptz NOT NULL DEFAULT now();
GRANT INSERT, UPDATE, DELETE ON roles TO relay_app;

CREATE FUNCTION protect_system_roles() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF current_user = 'relay_app' AND (
        (TG_OP = 'INSERT' AND NEW.organization_id IS NULL)
        OR (TG_OP <> 'INSERT' AND OLD.organization_id IS NULL)
        OR (TG_OP = 'UPDATE' AND NEW.organization_id IS DISTINCT FROM OLD.organization_id)
    ) THEN
        RAISE EXCEPTION 'permission denied: system roles are read-only'
            USING ERRCODE = '42501';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_roles_protect_system BEFORE INSERT OR UPDATE OR DELETE ON roles
    FOR EACH ROW EXECUTE FUNCTION protect_system_roles();

-- ---------------------------------------------------------------- notifications
ALTER TABLE organization_memberships
    ADD COLUMN notification_prefs jsonb NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN last_digest_at timestamptz;
CREATE INDEX ix_notifications_unread ON notifications (recipient_membership_id)
    WHERE read_at IS NULL;

-- ---------------------------------------------------------------- organizations
ALTER TABLE organizations ADD COLUMN deletion_requested_at timestamptz;

-- ---------------------------------------------------------------- leads
ALTER TABLE leads ADD COLUMN closed_at timestamptz;
UPDATE leads SET closed_at = leads.last_activity_at
    FROM pipeline_stages s
    WHERE s.id = leads.stage_id AND s.kind IN ('won', 'lost');
CREATE INDEX ix_leads_org_closed ON leads (organization_id, closed_at) WHERE closed_at IS NOT NULL;

-- ---------------------------------------------------------------- media
CREATE TABLE media (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id  uuid REFERENCES organizations(id) ON DELETE CASCADE,
    user_id          uuid REFERENCES users(id) ON DELETE CASCADE,
    kind             text NOT NULL CHECK (kind IN ('org_logo', 'avatar')),
    content_type     text NOT NULL CHECK (content_type IN ('image/png', 'image/jpeg', 'image/webp')),
    size_bytes       integer NOT NULL CHECK (size_bytes BETWEEN 1 AND 524288),
    sha256           text NOT NULL,
    data             bytea NOT NULL,
    created_at       timestamptz NOT NULL DEFAULT now(),
    CHECK ((kind = 'org_logo' AND organization_id IS NOT NULL) OR (kind = 'avatar' AND user_id IS NOT NULL))
);
CREATE INDEX ix_media_org ON media (organization_id);
CREATE INDEX ix_media_user ON media (user_id);
ALTER TABLE media ENABLE ROW LEVEL SECURITY;
ALTER TABLE media FORCE ROW LEVEL SECURITY;
-- Logos belong to one organization; profile photos (no organization) can be
-- shown wherever that person appears.
CREATE POLICY tenant_isolation ON media
    USING (app_rls_bypass() OR organization_id IS NULL OR organization_id = app_current_org())
    WITH CHECK (app_rls_bypass() OR organization_id IS NULL OR organization_id = app_current_org());
"""

DOWNGRADE_SQL = r"""
DROP TABLE IF EXISTS media;
DROP INDEX IF EXISTS ix_leads_org_closed;
ALTER TABLE leads DROP COLUMN IF EXISTS closed_at;
ALTER TABLE organizations DROP COLUMN IF EXISTS deletion_requested_at;
DROP INDEX IF EXISTS ix_notifications_unread;
ALTER TABLE organization_memberships DROP COLUMN IF EXISTS notification_prefs,
    DROP COLUMN IF EXISTS last_digest_at;
DELETE FROM roles WHERE organization_id IS NOT NULL
    AND id NOT IN (SELECT role_id FROM organization_memberships)
    AND id NOT IN (SELECT role_id FROM invitations);
DROP TRIGGER IF EXISTS trg_roles_protect_system ON roles;
DROP FUNCTION IF EXISTS protect_system_roles();
REVOKE INSERT, UPDATE, DELETE ON roles FROM relay_app;
ALTER TABLE roles DROP COLUMN IF EXISTS updated_at;
ALTER TABLE roles DROP COLUMN IF EXISTS permissions;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
