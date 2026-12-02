"""let an invited caregiver see the invites addressed to them

An invite names a phone number; caregiver_user_id stays NULL until it is accepted, so
RLS (links_caregiver_read: caregiver_user_id = caller) hides pending invites from the
very person who has to accept them, and the app had no way to show the request.

caregiver_pending_invites() returns the pending invites addressed to the caller's
phone (caller with a verified email, as caregiver_accept_invite requires): who is
inviting and which categories they would share. Nothing else about the patient.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-02
"""
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE FUNCTION medvault.caregiver_pending_invites()
        RETURNS TABLE (
          link_id            uuid,
          patient_user_id    uuid,
          patient_first_name varchar,
          patient_last_name  varchar,
          invited_at         timestamptz,
          categories         text[]
        )
        LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = medvault, pg_temp AS $$
          SELECT l.id, l.patient_user_id, p.first_name, p.last_name, l.invited_at,
                 ARRAY(
                   SELECT cp.category::text FROM caregiver_permissions cp
                   WHERE cp.link_id = l.id AND cp.can_view
                   ORDER BY cp.category
                 )
          FROM caregiver_links l
          JOIN users me ON me.id = current_user_id() AND me.email_verified_at IS NOT NULL
          JOIN users p ON p.id = l.patient_user_id
          WHERE l.status = 'pending'
            AND l.invited_phone_e164 = me.phone_e164
            AND l.patient_user_id <> me.id
          ORDER BY l.invited_at DESC
        $$;

        GRANT EXECUTE ON FUNCTION medvault.caregiver_pending_invites() TO app_user;
    """)


def downgrade():
    op.execute("DROP FUNCTION medvault.caregiver_pending_invites();")
