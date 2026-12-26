"""Phase 2: organizations, users, roles, memberships, invitations, sessions,
password resets, audit log, the limited app role and row-level security.

Written as plain SQL on purpose: you can read exactly what PostgreSQL will do,
and row-level security has no SQLAlchemy equivalent anyway.
docs/DATABASE.md explains every table; docs/SECURITY.md explains RLS.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE_SQL = r"""
-- ---------------------------------------------------------------- helpers
-- Which organization is this transaction working for? (set by the API)
CREATE FUNCTION app_current_org() RETURNS uuid
    LANGUAGE sql STABLE
    AS $$ SELECT NULLIF(current_setting('app.current_org', true), '')::uuid $$;

-- Is this a deliberate system lookup across organizations? (see tenancy.py)
CREATE FUNCTION app_rls_bypass() RETURNS boolean
    LANGUAGE sql STABLE
    AS $$ SELECT COALESCE(current_setting('app.rls_bypass', true), '') = 'on' $$;

-- Keeps updated_at current on every UPDATE.
CREATE FUNCTION set_updated_at() RETURNS trigger
    LANGUAGE plpgsql
    AS $$ BEGIN NEW.updated_at := now(); RETURN NEW; END $$;

-- ---------------------------------------------------------------- organizations
CREATE TABLE organizations (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name          text NOT NULL CHECK (char_length(btrim(name)) BETWEEN 1 AND 120),
    slug          text NOT NULL CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$' AND char_length(slug) <= 60),
    industry      text NOT NULL DEFAULT 'Real Estate',
    website       text,
    phone         text,
    description   text,
    timezone      text NOT NULL DEFAULT 'Asia/Karachi',
    currency      char(3) NOT NULL DEFAULT 'PKR',
    date_format   text NOT NULL DEFAULT 'DD MMM YYYY',
    language      text NOT NULL DEFAULT 'en',
    logo_path     text,
    seat_limit    integer NOT NULL DEFAULT 10 CHECK (seat_limit > 0),
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_organizations_slug UNIQUE (slug)
);
CREATE TRIGGER trg_organizations_updated_at BEFORE UPDATE ON organizations
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- ---------------------------------------------------------------- users
CREATE TABLE users (
    id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email                 text NOT NULL CHECK (email = lower(btrim(email)) AND position('@' in email) > 1),
    password_hash         text NOT NULL,
    full_name             text NOT NULL CHECK (char_length(btrim(full_name)) BETWEEN 1 AND 120),
    avatar_path           text,
    timezone              text NOT NULL DEFAULT 'Asia/Karachi',
    email_signature       text,
    is_active             boolean NOT NULL DEFAULT true,
    email_verified_at     timestamptz,
    last_login_at         timestamptz,
    last_organization_id  uuid REFERENCES organizations(id) ON DELETE SET NULL,
    created_at            timestamptz NOT NULL DEFAULT now(),
    updated_at            timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_users_email UNIQUE (email)
);
CREATE TRIGGER trg_users_updated_at BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- ---------------------------------------------------------------- roles
-- organization_id NULL = built-in system role shared by every organization.
-- Custom roles (Phase 9) will carry their organization's id.
CREATE TABLE roles (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id  uuid REFERENCES organizations(id) ON DELETE CASCADE,
    key              text NOT NULL CHECK (key ~ '^[a-z][a-z0-9_]*$'),
    name             text NOT NULL,
    description      text NOT NULL DEFAULT '',
    is_system        boolean NOT NULL DEFAULT false,
    position         integer NOT NULL DEFAULT 0,
    created_at       timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_roles_system_key ON roles (key) WHERE organization_id IS NULL;
CREATE UNIQUE INDEX uq_roles_org_key ON roles (organization_id, key) WHERE organization_id IS NOT NULL;

INSERT INTO roles (key, name, description, is_system, position) VALUES
    ('owner',         'Owner',         'Full access, including billing and deleting the organization.', true, 1),
    ('admin',         'Admin',         'Settings, team, integrations and all data',                      true, 2),
    ('sales_manager', 'Sales Manager', 'Assign leads, approve emails, see whole pipeline',               true, 3),
    ('sales_agent',   'Sales Agent',   'Work on assigned leads and draft replies',                       true, 4);

-- ---------------------------------------------------------------- memberships
-- users <-> organizations is many-to-many: one person can belong to several
-- organizations, with a different role in each.
CREATE TABLE organization_memberships (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id     uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id             uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role_id             uuid NOT NULL REFERENCES roles(id) ON DELETE RESTRICT,
    status              text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'deactivated')),
    invited_by_user_id  uuid REFERENCES users(id) ON DELETE SET NULL,
    joined_at           timestamptz NOT NULL DEFAULT now(),
    deactivated_at      timestamptz,
    last_active_at      timestamptz,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_organization_memberships_org_user UNIQUE (organization_id, user_id)
);
CREATE INDEX ix_organization_memberships_user_id ON organization_memberships (user_id);
CREATE TRIGGER trg_memberships_updated_at BEFORE UPDATE ON organization_memberships
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- ---------------------------------------------------------------- invitations
CREATE TABLE invitations (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id     uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    email               text NOT NULL CHECK (email = lower(btrim(email))),
    full_name           text,
    role_id             uuid NOT NULL REFERENCES roles(id) ON DELETE RESTRICT,
    token_hash          text NOT NULL,
    message             text CHECK (message IS NULL OR char_length(message) <= 500),
    invited_by_user_id  uuid REFERENCES users(id) ON DELETE SET NULL,
    expires_at          timestamptz NOT NULL,
    last_sent_at        timestamptz NOT NULL DEFAULT now(),
    accepted_at         timestamptz,
    accepted_user_id    uuid REFERENCES users(id) ON DELETE SET NULL,
    revoked_at          timestamptz,
    created_at          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_invitations_token_hash UNIQUE (token_hash)
);
-- At most one open invitation per email per organization.
CREATE UNIQUE INDEX uq_invitations_open_email ON invitations (organization_id, email)
    WHERE accepted_at IS NULL AND revoked_at IS NULL;

-- ---------------------------------------------------------------- sessions
CREATE TABLE user_sessions (
    id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                 uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash              text NOT NULL,
    active_organization_id  uuid REFERENCES organizations(id) ON DELETE SET NULL,
    remember                boolean NOT NULL DEFAULT false,
    user_agent              text,
    ip_address              text,
    created_at              timestamptz NOT NULL DEFAULT now(),
    last_seen_at            timestamptz NOT NULL DEFAULT now(),
    expires_at              timestamptz NOT NULL,
    CONSTRAINT uq_user_sessions_token_hash UNIQUE (token_hash)
);
CREATE INDEX ix_user_sessions_user_id ON user_sessions (user_id);

-- ---------------------------------------------------------------- password resets
CREATE TABLE password_reset_tokens (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash  text NOT NULL,
    expires_at  timestamptz NOT NULL,
    used_at     timestamptz,
    ip_address  text,
    created_at  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_password_reset_tokens_token_hash UNIQUE (token_hash)
);
CREATE INDEX ix_password_reset_tokens_user_id ON password_reset_tokens (user_id);

-- ---------------------------------------------------------------- audit log
-- Append-only record of important changes (who did what, when).
CREATE TABLE audit_logs (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id  uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    actor_user_id    uuid REFERENCES users(id) ON DELETE SET NULL,
    action           text NOT NULL,
    entity_type      text NOT NULL,
    entity_id        uuid,
    metadata         jsonb NOT NULL DEFAULT '{}'::jsonb,
    ip_address       text,
    created_at       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_audit_logs_org_created ON audit_logs (organization_id, created_at DESC);

-- ---------------------------------------------------------------- row-level security
-- Tenant tables: a row is visible only to transactions working for its
-- organization (or to a deliberate system lookup). FORCE applies the rule to
-- the table owner too; superusers always skip RLS, which is why the API uses
-- the limited relay_app role.
ALTER TABLE invitations ENABLE ROW LEVEL SECURITY;
ALTER TABLE invitations FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON invitations
    USING (app_rls_bypass() OR organization_id = app_current_org())
    WITH CHECK (app_rls_bypass() OR organization_id = app_current_org());

ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON audit_logs
    USING (app_rls_bypass() OR organization_id = app_current_org())
    WITH CHECK (app_rls_bypass() OR organization_id = app_current_org());

-- ---------------------------------------------------------------- app role
-- relay_app: can read and write rows, cannot change tables, cannot skip RLS.
-- The API switches to it with SET ROLE (see app/core/database.py).
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'relay_app') THEN
        CREATE ROLE relay_app NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    END IF;
END $$;

DO $$
BEGIN
    -- Lets the migration user switch to relay_app (superusers can anyway).
    IF NOT pg_has_role(current_user, 'relay_app', 'MEMBER') THEN
        EXECUTE format('GRANT relay_app TO %I', current_user);
    END IF;
END $$;

GRANT USAGE ON SCHEMA public TO relay_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO relay_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO relay_app;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO relay_app;
REVOKE ALL ON alembic_version FROM relay_app;
-- System roles are fixed: the app may read them but not change them.
REVOKE INSERT, UPDATE, DELETE ON roles FROM relay_app;
-- Audit entries are never edited or removed by the app.
REVOKE UPDATE, DELETE ON audit_logs FROM relay_app;
-- Tables created by later migrations get the same rights automatically.
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO relay_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO relay_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT EXECUTE ON FUNCTIONS TO relay_app;
"""

DOWNGRADE_SQL = r"""
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLES FROM relay_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE USAGE, SELECT ON SEQUENCES FROM relay_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE EXECUTE ON FUNCTIONS FROM relay_app;
DROP TABLE IF EXISTS audit_logs;
DROP TABLE IF EXISTS password_reset_tokens;
DROP TABLE IF EXISTS user_sessions;
DROP TABLE IF EXISTS invitations;
DROP TABLE IF EXISTS organization_memberships;
DROP TABLE IF EXISTS roles;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS organizations;
DROP FUNCTION IF EXISTS set_updated_at();
DROP FUNCTION IF EXISTS app_rls_bypass();
DROP FUNCTION IF EXISTS app_current_org();
REVOKE ALL ON SCHEMA public FROM relay_app;
-- The relay_app role itself is kept: roles belong to the whole PostgreSQL
-- server, and another database (for example the test database) may use it.
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
