"""let every active caregiver see the patient's profile

Caring for someone without knowing who they are (name, date of birth, weight and
height) made no sense, yet patient_info was a per-link grant the patient could leave
off. caregiver_can() now answers 'view' on patient_info for any active link, with or
without a permission row. Everything built on it follows: the profiles_caregiver_read
policy and patient_basics() (0008), which names the patient in the caregiver's list.

Only viewing changes. Recording a measurement still needs can_upload on patient_info,
and viewing originals or exporting still need their own grants.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-02
"""
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def _caregiver_can(patient_info_always_visible: bool) -> str:
    implicit_view = (
        """EXISTS (
            SELECT 1
            FROM caregiver_links l
            WHERE l.patient_user_id   = p_patient
              AND l.caregiver_user_id = current_user_id()
              AND l.status            = 'active'
              AND p_category          = 'patient_info'
              AND p_action            = 'view'
          )
          OR"""
        if patient_info_always_visible
        else ""
    )
    return f"""
        CREATE OR REPLACE FUNCTION medvault.caregiver_can(
          p_patient  uuid,
          p_category medvault.data_category,
          p_action   text
        )
        RETURNS boolean
        LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = medvault, pg_temp AS $$
          SELECT {implicit_view}
          EXISTS (
            SELECT 1
            FROM caregiver_links l
            JOIN caregiver_permissions p ON p.link_id = l.id
            WHERE l.patient_user_id   = p_patient
              AND l.caregiver_user_id = current_user_id()
              AND l.status            = 'active'
              AND p.category          = p_category
              AND CASE p_action
                    WHEN 'view'          THEN p.can_view
                    WHEN 'view_original' THEN p.can_view_original
                    WHEN 'export'        THEN p.can_export
                    WHEN 'upload'        THEN p.can_upload
                    ELSE false
                  END
          )
        $$;
    """


def upgrade():
    op.execute(_caregiver_can(patient_info_always_visible=True))


def downgrade():
    op.execute(_caregiver_can(patient_info_always_visible=False))
