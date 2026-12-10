"""sign-up with OK without the emailed code

A sign-up that starts with "Sign in with OK" may be activated without the emailed
code (product decision, 2026-12-10, OK_SIGNUP_EMAIL_CODE=false): OK has already
proven who is signing up, and the account is linked to that OK account at once.
Its email is stored but NOT proven, so it must not count as verified.

1. users.external_verified_at: when an external identity provider (OK) stood in for
   the emailed code at sign-up. email_verified_at stays NULL for such accounts, so
   everything that needs a proven email (caregiver_accept_invite, 0015) still
   refuses them until the email is confirmed.
2. users_verified_consistency: an active account is proven by its email OR by an
   external provider.
3. auth_activate_external_user(id): like auth_activate_user, but sets
   external_verified_at instead of email_verified_at.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-10
"""
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE medvault.users
          ADD COLUMN external_verified_at timestamptz,
          DROP CONSTRAINT users_verified_consistency,
          ADD CONSTRAINT users_verified_consistency
            CHECK (status = 'pending_verification'
                   OR email_verified_at IS NOT NULL
                   OR external_verified_at IS NOT NULL);

        CREATE FUNCTION medvault.auth_activate_external_user(
          p_user_id uuid
        ) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = medvault, pg_temp AS $$
        BEGIN
          UPDATE users
          SET status = 'active',
              external_verified_at = COALESCE(external_verified_at, now())
          WHERE id = p_user_id
            AND status = 'pending_verification';
          RETURN FOUND;
        END $$;

        REVOKE ALL ON FUNCTION medvault.auth_activate_external_user(uuid) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION medvault.auth_activate_external_user(uuid) TO app_user;
    """)


def downgrade():
    # Accounts activated through OK would break the old rule; count their sign-up
    # as the verification so the constraint can come back.
    op.execute("""
        DROP FUNCTION IF EXISTS medvault.auth_activate_external_user(uuid);

        UPDATE medvault.users
        SET email_verified_at = external_verified_at
        WHERE email_verified_at IS NULL AND external_verified_at IS NOT NULL;

        ALTER TABLE medvault.users
          DROP CONSTRAINT users_verified_consistency,
          ADD CONSTRAINT users_verified_consistency
            CHECK (status = 'pending_verification' OR email_verified_at IS NOT NULL),
          DROP COLUMN external_verified_at;
    """)
