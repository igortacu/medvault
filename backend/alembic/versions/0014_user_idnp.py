"""every patient account carries its own IDNP

The IDNP is given at sign-up and is what identifies the patient to a hospital, so the
backend connects institutions with the account's own IDNP instead of one the client
types (which let anyone pull another person's records).

1. users.idnp_ciphertext + idnp_key_version: the IDNP encrypted with the metadata
   keyring (AES-256-GCM, app/auth/idnp.py). Never stored in clear.
2. users.idnp_hash: keyed HMAC of the IDNP, UNIQUE, so one IDNP belongs to one
   account. All three columns are set together or not at all. Rows created before
   this migration have none; the dev seed fills the demo accounts.
3. A trigger keeps the IDNP fixed once set: it cannot be changed or removed.
4. auth_register_user takes the encrypted IDNP and its hash. A verified account
   holding the phone, the email OR the IDNP yields NULL (the API answers with a
   decoy, as before). Unverified rows holding any of them are removed first, so an
   abandoned sign-up cannot squat an IDNP either (0011's rule).

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-02
"""
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE medvault.users
          ADD COLUMN idnp_ciphertext  bytea,
          ADD COLUMN idnp_key_version smallint,
          ADD COLUMN idnp_hash        bytea,
          ADD CONSTRAINT users_idnp_hash_unique UNIQUE (idnp_hash),
          ADD CONSTRAINT users_idnp_all_or_none CHECK (
            (idnp_ciphertext IS NULL AND idnp_key_version IS NULL AND idnp_hash IS NULL)
            OR (idnp_ciphertext IS NOT NULL AND idnp_key_version IS NOT NULL
                AND idnp_hash IS NOT NULL)
          );

        CREATE FUNCTION medvault.users_idnp_immutable() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
          IF OLD.idnp_hash IS NOT NULL AND NEW.idnp_hash IS DISTINCT FROM OLD.idnp_hash THEN
            RAISE EXCEPTION 'the IDNP of an account cannot be changed';
          END IF;
          RETURN NEW;
        END $$;

        CREATE TRIGGER users_idnp_immutable
          BEFORE UPDATE OF idnp_hash ON medvault.users
          FOR EACH ROW EXECUTE FUNCTION medvault.users_idnp_immutable();

        DROP FUNCTION medvault.auth_register_user(varchar, varchar, varchar, varchar, date, text);

        CREATE FUNCTION medvault.auth_register_user(
          p_first_name       varchar,
          p_last_name        varchar,
          p_phone_e164       varchar,
          p_email            varchar,
          p_date_of_birth    date,
          p_password_hash    text,
          p_idnp_ciphertext  bytea,
          p_idnp_key_version smallint,
          p_idnp_hash        bytea
        ) RETURNS uuid
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = medvault, pg_temp AS $$
        DECLARE
          v_id uuid;
        BEGIN
          -- NULL when the phone, the email or the IDNP belongs to a verified account.
          IF EXISTS (
            SELECT 1 FROM users
            WHERE (phone_e164 = p_phone_e164 OR email = p_email OR idnp_hash = p_idnp_hash)
              AND status <> 'pending_verification'
          ) THEN
            RETURN NULL;
          END IF;

          -- Abandoned sign-ups never hold an identifier against a new one.
          DELETE FROM users
          WHERE (phone_e164 = p_phone_e164 OR email = p_email OR idnp_hash = p_idnp_hash)
            AND status = 'pending_verification';

          INSERT INTO users
            (first_name, last_name, phone_e164, email, date_of_birth, password_hash,
             idnp_ciphertext, idnp_key_version, idnp_hash)
          VALUES
            (p_first_name, p_last_name, p_phone_e164, p_email, p_date_of_birth,
             p_password_hash, p_idnp_ciphertext, p_idnp_key_version, p_idnp_hash)
          RETURNING id INTO v_id;
          RETURN v_id;
        EXCEPTION WHEN unique_violation THEN
          -- A concurrent sign-up won the race for one of the identifiers.
          RETURN NULL;
        END $$;

        GRANT EXECUTE ON FUNCTION medvault.auth_register_user(
          varchar, varchar, varchar, varchar, date, text, bytea, smallint, bytea
        ) TO app_user;
    """)


def downgrade():
    op.execute("""
        DROP FUNCTION medvault.auth_register_user(
          varchar, varchar, varchar, varchar, date, text, bytea, smallint, bytea
        );

        CREATE FUNCTION medvault.auth_register_user(
          p_first_name    varchar,
          p_last_name     varchar,
          p_phone_e164    varchar,
          p_email         varchar,
          p_date_of_birth date,
          p_password_hash text
        ) RETURNS uuid
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = medvault, pg_temp AS $$
        DECLARE
          v_id uuid;
        BEGIN
          IF EXISTS (
            SELECT 1 FROM users
            WHERE (phone_e164 = p_phone_e164 OR email = p_email)
              AND status <> 'pending_verification'
          ) THEN
            RETURN NULL;
          END IF;

          DELETE FROM users
          WHERE (phone_e164 = p_phone_e164 OR email = p_email)
            AND status = 'pending_verification';

          INSERT INTO users
            (first_name, last_name, phone_e164, email, date_of_birth, password_hash)
          VALUES
            (p_first_name, p_last_name, p_phone_e164, p_email, p_date_of_birth, p_password_hash)
          RETURNING id INTO v_id;
          RETURN v_id;
        EXCEPTION WHEN unique_violation THEN
          RETURN NULL;
        END $$;

        GRANT EXECUTE ON FUNCTION
          medvault.auth_register_user(varchar, varchar, varchar, varchar, date, text)
        TO app_user;

        DROP TRIGGER users_idnp_immutable ON medvault.users;
        DROP FUNCTION medvault.users_idnp_immutable();

        ALTER TABLE medvault.users
          DROP CONSTRAINT users_idnp_all_or_none,
          DROP CONSTRAINT users_idnp_hash_unique,
          DROP COLUMN idnp_hash,
          DROP COLUMN idnp_key_version,
          DROP COLUMN idnp_ciphertext;
    """)
