"""external sign-in identities (Odnoklassniki / OK.ru login)

An account can be linked to an account at an external identity provider, then signed
in with it instead of the password. The provider only replaces the password step:
the emailed one-time code is still required (D15), so a link never weakens sign-in.

1. user_identities: one row per (account, provider), holding the provider's stable
   user id (`provider_subject`, the OK uid). Nothing else from the provider is kept:
   no tokens, no name, no email. A provider account links to at most one MedVault
   account, and an account to at most one account per provider.
   RLS: owner-only, like patient_profiles. Rows are only ever created from a signed-in
   session (linking), never from the provider's data alone, so a matching email at
   the provider can never take over an account.
2. auth_lookup_by_identity(provider, subject): SECURITY DEFINER pre-session lookup for
   "Sign in with OK", like auth_lookup_for_signin. Returns the account's id, phone
   (lockouts and rate limits are keyed by it), email (where the code goes) and status.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-07
"""
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE medvault.user_identities (
          id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
          user_id          uuid NOT NULL REFERENCES medvault.users(id) ON DELETE CASCADE,
          provider         varchar(32) NOT NULL,
          provider_subject varchar(128) NOT NULL,
          linked_at        timestamptz NOT NULL DEFAULT now(),
          CONSTRAINT user_identities_provider_format CHECK (provider ~ '^[a-z][a-z0-9_]{1,31}$'),
          CONSTRAINT user_identities_subject_unique UNIQUE (provider, provider_subject),
          CONSTRAINT user_identities_one_per_provider UNIQUE (user_id, provider)
        );

        ALTER TABLE medvault.user_identities ENABLE ROW LEVEL SECURITY;
        ALTER TABLE medvault.user_identities FORCE ROW LEVEL SECURITY;

        CREATE POLICY identities_owner ON medvault.user_identities
          USING (user_id = medvault.current_user_id())
          WITH CHECK (user_id = medvault.current_user_id());

        GRANT SELECT, INSERT, DELETE ON medvault.user_identities TO app_user;

        CREATE FUNCTION medvault.auth_lookup_by_identity(
          p_provider varchar,
          p_subject  varchar
        ) RETURNS TABLE (
          id     uuid,
          phone  varchar,
          email  varchar,
          status medvault.user_status
        )
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = medvault, pg_temp AS $$
          SELECT u.id, u.phone_e164, u.email, u.status
          FROM user_identities i
          JOIN users u ON u.id = i.user_id
          WHERE i.provider = p_provider AND i.provider_subject = p_subject
        $$;

        REVOKE ALL ON FUNCTION medvault.auth_lookup_by_identity(varchar, varchar) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION medvault.auth_lookup_by_identity(varchar, varchar) TO app_user;
    """)


def downgrade():
    op.execute("""
        DROP FUNCTION IF EXISTS medvault.auth_lookup_by_identity(varchar, varchar);
        DROP TABLE IF EXISTS medvault.user_identities;
    """)
