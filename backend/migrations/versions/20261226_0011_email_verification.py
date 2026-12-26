"""Phase 11: email verification at sign-up.

email_verification_tokens: one-time links emailed after sign-up (and on
"resend"). Only the SHA-256 of each link is stored, like password resets.
`users.email_verified_at` already exists (Phase 2); invited users are verified
by the invitation link they opened.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-26
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE_SQL = r"""
CREATE TABLE email_verification_tokens (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    email       text NOT NULL,
    token_hash  text NOT NULL,
    expires_at  timestamptz NOT NULL,
    used_at     timestamptz,
    created_at  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_email_verification_tokens_token_hash UNIQUE (token_hash)
);
CREATE INDEX ix_email_verification_tokens_user_id ON email_verification_tokens (user_id);
-- Accounts made before this feature existed are treated as confirmed, so
-- nobody already using Relay is suddenly asked to verify.
UPDATE users SET email_verified_at = created_at WHERE email_verified_at IS NULL;
"""

DOWNGRADE_SQL = r"""
DROP TABLE IF EXISTS email_verification_tokens;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
