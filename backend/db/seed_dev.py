"""Idempotent development seed for the MedVault app database.

Run against a DEV database only — it inserts demo people and medical data. It is
NOT a migration (keeps demo/PII out of every environment) and connects as the
`migrator` role, which holds BYPASSRLS, since RLS is forced on every user table.

Usage (from backend/, with .env providing DATABASE_URL):
    python -m db.seed_dev

Re-runnable: every row uses a fixed UUID and ON CONFLICT DO NOTHING.
All demo accounts share the password below.

The seeded self-uploads get a small sample file (db/sample_files) in MinIO, so their
originals open; that step needs MINIO_ENDPOINT and the MinIO credentials.
"""
from __future__ import annotations

import datetime
import hashlib
import io
import json
import os
import time
from pathlib import Path
from uuid import UUID

import psycopg2
from argon2 import PasswordHasher

from app.auth import idnp

DEV_PASSWORD = "Parola123!"  # meets the signup rules; dev only

# --- demo people --------------------------------------------------------------
# Patients: (id, first, last, phone, dob, weight_kg, height_cm)
PATIENTS = [
    (UUID("10000000-0000-0000-0000-000000000001"), "Maria", "Rusu", "+37369000001", datetime.date(1958, 3, 14), 72.4, 164.0),
    (UUID("10000000-0000-0000-0000-000000000002"), "Ion", "Popa", "+37369000002", datetime.date(1949, 11, 2), 81.0, 176.5),
    (UUID("10000000-0000-0000-0000-000000000003"), "Elena", "Ciobanu", "+37369000003", datetime.date(1965, 6, 28), 60.2, 159.0),
    # Maria's relative; the mock API has records for him (IDNP 0798727493313).
    (UUID("10000000-0000-0000-0000-000000000004"), "Martin", "Rusu", "+37369000004", datetime.date(1961, 1, 30), 78.0, 172.0),
]
# Caregivers: (id, first, last, phone, dob)
CAREGIVERS = [
    (UUID("20000000-0000-0000-0000-000000000001"), "Andrei", "Rusu", "+37369100001", datetime.date(1985, 1, 20)),
    (UUID("20000000-0000-0000-0000-000000000002"), "Daniela", "Munteanu", "+37369100002", datetime.date(1990, 9, 5)),
]

_P1, _P2, _P3, _P4 = (p[0] for p in PATIENTS)
_C1, _C2 = (c[0] for c in CAREGIVERS)

# Every account has an IDNP (migration 0014). The patients' match the institution
# mock's fixtures (institution_mock/README.md), so connecting a hospital finds their
# records; the caregivers' are known to no institution.
IDNPS = {
    _P1: "2001234567891",  # Maria Rusu
    _P2: "2049011020012",  # Ion Popa
    _P3: "2065062800135",  # Elena Ciobanu
    _C1: "2085012000448",  # Andrei Rusu
    _C2: "2090090500513",  # Daniela Munteanu
}

# Caregiver links: (id, patient, caregiver_or_None, invited_first, invited_last, invited_phone, status)
LINKS = [
    (UUID("30000000-0000-0000-0000-000000000001"), _P1, _C1, "Andrei", "Rusu", "+37369100001", "active"),
    (UUID("30000000-0000-0000-0000-000000000002"), _P2, _C2, "Daniela", "Munteanu", "+37369100002", "active"),
    # A pending invite (not yet accepted): caregiver_user_id stays NULL until acceptance.
    (UUID("30000000-0000-0000-0000-000000000003"), _P1, None, "Daniela", "Munteanu", "+37369100002", "pending"),
    # Maria as caregiver.
    (UUID("30000000-0000-0000-0000-000000000004"), _P2, _P1, "Maria", "Rusu", "+37369000001", "active"),
    (UUID("30000000-0000-0000-0000-000000000005"), _P3, _P1, "Maria", "Rusu", "+37369000001", "active"),
    (UUID("30000000-0000-0000-0000-000000000006"), _P4, _P1, "Maria", "Rusu", "+37369000001", "active"),
    # A past caregiver of Maria, revoked by her: her list shows active, pending and revoked.
    (UUID("30000000-0000-0000-0000-000000000007"), _P1, _P3, "Elena", "Ciobanu", "+37369000003", "revoked"),
]

# Per-link permissions: link_id -> [(category, can_view, can_view_original, can_export, can_upload)]
# Every active caregiver sees the patient's profile (migration 0016), so patient_info
# rows are only here to let a caregiver record measurements (can_upload).
PERMISSIONS = {
    LINKS[0][0]: [
        ("prescriptions", True, True, True, False),
        ("analyses", True, True, False, False),
        ("certificates", True, False, False, False),
        ("patient_info", True, False, False, True),  # may update Maria's measurement
        ("other_med_info", True, False, False, True),  # uploaded Maria's allergy record
    ],
    LINKS[1][0]: [
        ("prescriptions", True, False, False, False),
    ],
    # Ion -> Maria: every category, with most actions.
    LINKS[3][0]: [
        ("diagnoses", True, True, False, False),
        ("certificates", True, True, True, False),
        ("analyses", True, True, True, True),
        ("prescriptions", True, True, True, True),
        ("patient_info", True, False, False, True),
        ("other_med_info", True, False, False, False),
    ],
    # Elena -> Maria: analyses, view only.
    LINKS[4][0]: [
        ("analyses", True, False, False, False),
    ],
    # Martin -> Maria: medium access.
    LINKS[5][0]: [
        ("diagnoses", True, True, False, False),
        ("analyses", True, True, False, False),
        ("prescriptions", True, False, False, False),
    ],
}

# Fixture patient ids in the mock API (institution_mock/fixtures/<institution>/Patient.json).
MOCK_REFS = {
    "maria": {
        "imsp-scr-t-mosneaga": "Patient/pat-41128",
        "medpark": "Patient/pat-20214",
        "imsp-institutul-cardiologie": "Patient/pat-26265",
    },
    "martin": {
        "imsp-institutul-cardiologie": "Patient/pat-36348",
        "imsp-scm-balti": "Patient/pat-16721",
    },
}
# Refs written by earlier versions of this seed that match no mock patient.
_STALE_REFS = ["Patient/pat-001", "Patient/pat-101"]

SCOPES = ["patient/Patient.read", "patient/Observation.read", "offline_access"]

# Connections: (id, patient, institution external_id, origin, status, fhir_patient_ref)
CONNECTIONS = [
    (UUID("40000000-0000-0000-0000-000000000001"), _P1, "imsp-scr-t-mosneaga", "auto_public", "active", MOCK_REFS["maria"]["imsp-scr-t-mosneaga"]),
    (UUID("40000000-0000-0000-0000-000000000002"), _P1, "medpark", "user_added", "active", MOCK_REFS["maria"]["medpark"]),
    (UUID("40000000-0000-0000-0000-000000000003"), _P1, "imsp-institutul-cardiologie", "auto_public", "revoked", MOCK_REFS["maria"]["imsp-institutul-cardiologie"]),
    # Ion has no record in the mock API; this ref is a placeholder.
    (UUID("40000000-0000-0000-0000-000000000004"), _P2, "imsp-scr-t-mosneaga", "auto_public", "active", "Patient/pat-001"),
    (UUID("40000000-0000-0000-0000-000000000005"), _P3, "medpark", "user_added", "no_match", None),
    (UUID("40000000-0000-0000-0000-000000000006"), _P4, "imsp-institutul-cardiologie", "auto_public", "active", MOCK_REFS["martin"]["imsp-institutul-cardiologie"]),
    (UUID("40000000-0000-0000-0000-000000000007"), _P4, "imsp-scm-balti", "auto_public", "active", MOCK_REFS["martin"]["imsp-scm-balti"]),
]

# Self-uploaded documents:
# (id, patient, uploaded_by, category, document_type, title, mime, ext, date, specialty, issuer, practitioner)
DOCUMENTS = [
    (UUID("50000000-0000-0000-0000-000000000001"), _P1, _P1, "certificates", "illness_certificate",
     "Fitness certificate", "application/pdf", "pdf", datetime.date(2026, 4, 2), "Family Medicine", "Terramed", "Dr. Victor Moraru"),
    (UUID("50000000-0000-0000-0000-000000000002"), _P1, _P1, "prescriptions", "prescription",
     "Amoxicillin prescription (self-scanned)", "image/jpeg", "jpg", datetime.date(2026, 5, 11), "General Medicine", None, "Dr. Andrei Rusu"),
    (UUID("50000000-0000-0000-0000-000000000003"), _P2, _P2, "analyses", "blood_test",
     "Blood test results (self-scanned)", "application/pdf", "pdf", datetime.date(2026, 5, 20), "Hematology", None, None),
    (UUID("50000000-0000-0000-0000-000000000004"), _P1, _P1, "diagnoses", "diagnosis_record",
     "Cardiology diagnosis note", "application/pdf", "pdf", datetime.date(2026, 3, 10), "Cardiology", "IMSP Institutul de Cardiologie", "Dr. Mihai Popa"),
    # Maria: fill the categories she was missing; one uploaded by her caregiver Andrei.
    (UUID("50000000-0000-0000-0000-000000000005"), _P1, _P1, "analyses", "blood_test",
     "Complete blood count", "application/pdf", "pdf", datetime.date(2026, 6, 15), "Hematology", "Medpark", "Dr. Ana Cojocaru"),
    (UUID("50000000-0000-0000-0000-000000000006"), _P1, _P1, "analyses", "ecg_report",
     "ECG report", "application/pdf", "pdf", datetime.date(2026, 8, 21), "Cardiology", "IMSP Institutul de Cardiologie", "Dr. Mihai Popa"),
    (UUID("50000000-0000-0000-0000-000000000007"), _P1, _C1, "other_med_info", "allergy_record",
     "Penicillin allergy record", "image/jpeg", "jpg", datetime.date(2026, 7, 3), "Allergology", "Terramed", "Dr. Victor Moraru"),
    # Ion: content in every category Maria can see; one uploaded by Maria as his caregiver.
    (UUID("50000000-0000-0000-0000-000000000008"), _P2, _P2, "diagnoses", "consultation_report",
     "Neurology consultation", "application/pdf", "pdf", datetime.date(2026, 2, 18), "Neurology", "Spitalul Clinic Republican „Timofei Moșneaga”", "Dr. Sergiu Lungu"),
    (UUID("50000000-0000-0000-0000-000000000009"), _P2, _P2, "certificates", "health_certificate",
     "Health certificate", "application/pdf", "pdf", datetime.date(2026, 4, 9), "Family Medicine", None, "Dr. Victor Moraru"),
    (UUID("50000000-0000-0000-0000-000000000010"), _P2, _P2, "prescriptions", "medication_record",
     "Blood pressure medication", "application/pdf", "pdf", datetime.date(2026, 6, 1), "Cardiology", None, "Dr. Mihai Popa"),
    (UUID("50000000-0000-0000-0000-000000000011"), _P2, _P1, "analyses", "urinalysis",
     "Urinalysis (uploaded by Maria)", "image/jpeg", "jpg", datetime.date(2026, 9, 12), "Nephrology", None, None),
    (UUID("50000000-0000-0000-0000-000000000012"), _P2, _P2, "other_med_info", "discharge_summary",
     "Hospital discharge summary", "application/pdf", "pdf", datetime.date(2026, 2, 25), "Neurology", "Spitalul Clinic Republican „Timofei Moșneaga”", "Dr. Sergiu Lungu"),
    # Elena: Maria sees only the analysis; the prescription stays hidden from her.
    (UUID("50000000-0000-0000-0000-000000000013"), _P3, _P3, "analyses", "biochemistry_report",
     "Biochemistry panel", "application/pdf", "pdf", datetime.date(2026, 5, 7), "Endocrinology", "Medpark", None),
    (UUID("50000000-0000-0000-0000-000000000014"), _P3, _P3, "prescriptions", "prescription",
     "Thyroid medication prescription", "image/jpeg", "jpg", datetime.date(2026, 5, 9), "Endocrinology", None, "Dr. Irina Ursu"),
    # Martin.
    (UUID("50000000-0000-0000-0000-000000000015"), _P4, _P4, "diagnoses", "diagnosis_record",
     "Hypertension diagnosis", "application/pdf", "pdf", datetime.date(2026, 1, 22), "Cardiology", "IMSP Institutul de Cardiologie", "Dr. Mihai Popa"),
    (UUID("50000000-0000-0000-0000-000000000016"), _P4, _P4, "analyses", "ecg_report",
     "ECG report", "application/pdf", "pdf", datetime.date(2026, 10, 4), "Cardiology", "Spitalul Clinic Municipal Bălți", None),
]


DOCUMENTS_BUCKET = "medvault-documents"
SAMPLE_FILES = Path(__file__).resolve().parent / "sample_files"


def _sample_file(ext: str) -> bytes:
    """The stand-in original for a seeded document: one sample per file type."""
    return (SAMPLE_FILES / f"sample.{ext}").read_bytes()


def _load_dotenv() -> None:
    env_path = Path(__file__).resolve().parents[2] / ".env"
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


def _dsn() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL not set (expected the migrator connection).")
    # psycopg2 wants a bare postgresql:// URL, not the SQLAlchemy +psycopg2 form.
    return url.replace("+psycopg2", "")


def demo_email(first: str, last: str) -> str:
    """Demo address for a seeded account; example.com never receives real mail."""
    return f"{first}.{last}@example.com".lower()


def seed_users_and_profiles(cur, ph: PasswordHasher) -> None:
    pw_hash = ph.hash(DEV_PASSWORD)

    for uid, first, last, phone, dob, _w, _h in PATIENTS + [
        (c[0], c[1], c[2], c[3], c[4], None, None) for c in CAREGIVERS
    ]:
        # Rows seeded before emails existed carry the 0013 placeholder; give them
        # their demo address. Anything else a developer changed is left alone.
        cur.execute(
            """
            INSERT INTO medvault.users
              (id, first_name, last_name, phone_e164, email, date_of_birth,
               password_hash, status, phone_verified_at, email_verified_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'active', now(), now())
            ON CONFLICT (id) DO UPDATE
              SET email = EXCLUDED.email,
                  email_verified_at = COALESCE(medvault.users.email_verified_at, now())
              WHERE medvault.users.email LIKE '%%@users.invalid'
            """,
            (str(uid), first, last, phone, demo_email(first, last), dob, pw_hash),
        )
        # Accounts seeded before 0014 get their IDNP once; a set IDNP never changes.
        ciphertext, key_version = idnp.encrypt(IDNPS[uid])
        cur.execute(
            """
            UPDATE medvault.users
            SET idnp_ciphertext = %s, idnp_key_version = %s, idnp_hash = %s
            WHERE id = %s AND idnp_hash IS NULL
            """,
            (ciphertext, key_version, idnp.lookup_hash(IDNPS[uid]), str(uid)),
        )

    for uid, _f, _l, _p, _d, weight, height in PATIENTS:
        cur.execute(
            """
            INSERT INTO medvault.patient_profiles
              (user_id, weight_kg, height_cm, measurements_updated_at)
            VALUES (%s, %s, %s, now())
            ON CONFLICT (user_id) DO NOTHING
            """,
            (str(uid), weight, height),
        )


def seed_caregivers(cur) -> None:
    now = datetime.datetime.now(datetime.timezone.utc)
    for lid, patient, caregiver, inv_first, inv_last, inv_phone, status in LINKS:
        revoked = status == "revoked"
        # A revoked link was accepted earlier, then revoked by the patient.
        invited_at = now - datetime.timedelta(days=120) if revoked else now
        responded_at = (
            now - datetime.timedelta(days=118) if revoked
            else now if status == "active" else None
        )
        cur.execute(
            """
            INSERT INTO medvault.caregiver_links
              (id, patient_user_id, caregiver_user_id,
               invited_first_name, invited_last_name, invited_phone_e164,
               status, invited_at, responded_at, revoked_at, revoked_by_user_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO NOTHING
            """,
            (
                str(lid), str(patient),
                str(caregiver) if caregiver else None,
                inv_first, inv_last, inv_phone, status,
                invited_at, responded_at,
                now - datetime.timedelta(days=30) if revoked else None,
                str(patient) if revoked else None,
            ),
        )

    for lid, perms in PERMISSIONS.items():
        for category, can_view, can_view_original, can_export, can_upload in perms:
            cur.execute(
                """
                INSERT INTO medvault.caregiver_permissions
                  (link_id, category, can_view, can_view_original, can_export, can_upload)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (link_id, category) DO NOTHING
                """,
                (str(lid), category, can_view, can_view_original, can_export, can_upload),
            )


def seed_connections(cur) -> None:
    cur.execute("SELECT external_id, id FROM medvault.institutions")
    inst = {ext: iid for ext, iid in cur.fetchall()}

    now = datetime.datetime.now(datetime.timezone.utc)
    token = psycopg2.Binary(b"DEV_PLACEHOLDER_TOKEN")

    for cid, patient, ext, origin, status, patient_ref in CONNECTIONS:
        active = status == "active"
        revoked = status == "revoked"
        # A revoked connection must have its tokens wiped (conn_revoked_wipes_tokens).
        cur.execute(
            """
            INSERT INTO medvault.institution_connections
              (id, patient_user_id, institution_id, origin, status,
               consent_text_version, consented_at, requested_scopes, granted_scopes,
               fhir_patient_ref, access_token_ciphertext, access_token_expires_at,
               refresh_token_ciphertext, token_key_version, connected_at,
               last_fetched_at, revoked_at, revoked_by_user_id, failure_reason)
            VALUES (%s, %s, %s, %s, %s, 'v1', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO UPDATE
              SET fhir_patient_ref = EXCLUDED.fhir_patient_ref
              WHERE medvault.institution_connections.fhir_patient_ref = ANY(%s)
            """,
            (
                str(cid), str(patient), str(inst[ext]), origin, status,
                now,  # consented_at (given for active/revoked/no_match here)
                SCOPES,
                SCOPES if (active or revoked) else None,  # granted_scopes
                patient_ref,
                token if active else None,                # access_token_ciphertext
                (now + datetime.timedelta(minutes=15)) if active else None,
                token if active else None,                # refresh_token_ciphertext
                0 if active else None,                    # token_key_version
                now if (active or revoked) else None,     # connected_at
                now if active else None,                  # last_fetched_at
                now if revoked else None,                 # revoked_at
                str(patient) if revoked else None,        # revoked_by_user_id
                "no_match" if status == "no_match" else None,
                _STALE_REFS,  # earlier seeds' refs get the mock patient id
            ),
        )


def seed_documents(cur) -> None:
    for did, patient, uploader, category, dtype, title, mime, ext, ddate, specialty, issuer, practitioner in DOCUMENTS:
        object_key = f"seed/{did}.{ext}"
        content = _sample_file(ext)
        # Size and hash describe the sample file uploaded by upload_document_files;
        # updated on conflict so databases seeded before the files existed match too.
        cur.execute(
            """
            INSERT INTO medvault.documents
              (id, patient_user_id, uploaded_by_user_id, category, document_type,
               title_ciphertext, metadata_key_version, document_date, specialty,
               issuer_name, practitioner_name, storage_bucket, object_key,
               mime_type, size_bytes, sha256)
            VALUES (%s, %s, %s, %s, %s, %s, 0, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO UPDATE
              SET size_bytes = EXCLUDED.size_bytes, sha256 = EXCLUDED.sha256
            """,
            (
                str(did), str(patient), str(uploader), category, dtype,
                psycopg2.Binary(title.encode()),  # placeholder "ciphertext"
                ddate, specialty, issuer, practitioner,
                DOCUMENTS_BUCKET, object_key, mime, len(content),
                psycopg2.Binary(hashlib.sha256(content).digest()),
            ),
        )


def upload_document_files() -> int:
    """Store a sample file behind every seeded document (overwrites, so re-runnable)."""
    if not os.environ.get("MINIO_ENDPOINT"):
        print("  MINIO_ENDPOINT not set: seeded documents have no files to open.")
        return 0
    from app.storage.minio_client import get_minio_client

    minio = get_minio_client()
    # MinIO may still be starting when the compose `migrate` step runs.
    for attempt in range(15):
        try:
            if not minio.bucket_exists(DOCUMENTS_BUCKET):
                minio.make_bucket(DOCUMENTS_BUCKET)
            break
        except Exception as error:
            if attempt == 14:
                raise SystemExit(f"MinIO is unreachable, sample files not uploaded: {error}")
            time.sleep(2)

    for did, _patient, _uploader, _category, _dtype, _title, mime, ext, *_rest in DOCUMENTS:
        content = _sample_file(ext)
        minio.put_object(
            DOCUMENTS_BUCKET, f"seed/{did}.{ext}", io.BytesIO(content), len(content),
            content_type=mime,
        )
    return len(DOCUMENTS)


def seed_exports(cur) -> None:
    now = datetime.datetime.now(datetime.timezone.utc)
    cur.execute(
        """
        INSERT INTO medvault.data_exports
          (id, patient_user_id, requested_by_user_id, format, categories,
           status, storage_bucket, object_key, expires_at, completed_at)
        VALUES (%s, %s, %s, 'pdf', %s::medvault.data_category[], 'ready',
                'medvault-exports', 'seed/export-1.pdf', %s, %s)
        ON CONFLICT (id) DO NOTHING
        """,
        (
            "60000000-0000-0000-0000-000000000001", str(_P1), str(_P1),
            ["analyses", "prescriptions"],
            now + datetime.timedelta(minutes=30), now,
        ),
    )


def seed_audit(cur) -> None:
    # audit_logs.id is GENERATED ALWAYS, so ON CONFLICT can't help. The first three
    # entries predate per-entry keys and share one marker; later ones carry a
    # `seed_key` each, so new entries also reach databases seeded before them.
    cur.execute("SELECT external_id, id FROM medvault.institutions")
    inst = {ext: iid for ext, iid in cur.fetchall()}
    legacy = [
        ("connection.created", str(_P1), str(_P1), "institution_connection",
         "40000000-0000-0000-0000-000000000001", str(inst["imsp-scr-t-mosneaga"]), "success"),
        ("connection.revoked", str(_P1), str(_P1), "institution_connection",
         "40000000-0000-0000-0000-000000000003", str(inst["imsp-institutul-cardiologie"]), "success"),
        ("document.viewed", str(_C1), str(_P1), "document",
         "50000000-0000-0000-0000-000000000002", None, "success"),
    ]
    # (seed_key, action, actor, subject, resource_type, resource_id, institution, outcome)
    keyed = [
        ("maria-caregiver-accept-ion", "caregiver_accept", str(_P1), str(_P2), "caregiver_link",
         str(LINKS[3][0]), None, "success"),
        ("maria-vault-switch-ion", "vault_switch", str(_P1), str(_P2), None, None, None, "success"),
        ("maria-upload-ion-urinalysis", "upload_document", str(_P1), str(_P2), "document",
         "50000000-0000-0000-0000-000000000011", None, "success"),
        ("maria-view-ion-original", "view_original_document", str(_P1), str(_P2), "document",
         "50000000-0000-0000-0000-000000000010", None, "success"),
        ("andrei-upload-maria-allergy", "upload_document", str(_C1), str(_P1), "document",
         "50000000-0000-0000-0000-000000000007", None, "success"),
        ("maria-revoke-elena", "revoke_access", str(_P1), str(_P1), "caregiver_link",
         str(LINKS[6][0]), None, "success"),
    ]

    insert = """
        INSERT INTO medvault.audit_logs
          (actor_user_id, subject_patient_id, action, resource_type, resource_id,
           institution_id, outcome, metadata)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)
    """
    cur.execute(
        "SELECT count(*) FROM medvault.audit_logs "
        "WHERE metadata->>'seed' = 'true' AND NOT metadata ? 'seed_key'"
    )
    if not cur.fetchone()[0]:
        for action, actor, subject, rtype, rid, iid, outcome in legacy:
            cur.execute(insert, (actor, subject, action, rtype, rid, iid, outcome, '{"seed": true}'))

    for key, action, actor, subject, rtype, rid, iid, outcome in keyed:
        cur.execute(
            "SELECT 1 FROM medvault.audit_logs WHERE metadata->>'seed_key' = %s", (key,)
        )
        if cur.fetchone():
            continue
        metadata = json.dumps({"seed": True, "seed_key": key})
        cur.execute(insert, (actor, subject, action, rtype, rid, iid, outcome, metadata))


def main() -> None:
    _load_dotenv()
    ph = PasswordHasher()
    conn = psycopg2.connect(_dsn())
    try:
        with conn, conn.cursor() as cur:
            seed_users_and_profiles(cur, ph)
            seed_caregivers(cur)
            seed_connections(cur)
            seed_documents(cur)
            seed_exports(cur)
            seed_audit(cur)
            counts = {}
            for table in ("users", "patient_profiles", "caregiver_links",
                          "caregiver_permissions", "institution_connections",
                          "documents", "data_exports", "audit_logs"):
                cur.execute(f"SELECT count(*) FROM medvault.{table}")
                counts[table] = cur.fetchone()[0]
    finally:
        conn.close()

    print("Seeded app database (dev).")
    for table, n in counts.items():
        print(f"  {table:<22} {n}")
    print(f"  {'document files':<22} {upload_document_files()}")
    print(f"  demo password for every account: {DEV_PASSWORD}")
    print("  patients:  +37369000001..4   caregivers: +37369100001..2")
    print("  showcase:  Maria Rusu (+37369000001) cares for Ion, Elena and Martin")


if __name__ == "__main__":
    main()
