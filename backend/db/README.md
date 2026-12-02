# Dev database seed

`seed_dev.py` fills a **development** MedVault database with coherent demo data:
patients, caregivers, connections, self-uploaded documents, an export and audit
entries. It is **not** a migration — it never runs in prod — and is idempotent
(every row has a fixed id + `ON CONFLICT DO NOTHING`, audit rows are guarded by a
`seed` marker), so you can run it repeatedly.

## Prerequisites

- The schema is migrated to head: from `backend/`, `alembic upgrade head`.
- `.env` provides `DATABASE_URL` (the **migrator** connection — the script needs
  BYPASSRLS to write across the RLS-forced tables).
- Deps installed: `pip install -r requirements.txt` (uses `psycopg2`, `argon2-cffi`, `minio`).
- MinIO is running and `.env` provides `MINIO_ENDPOINT`, `MINIO_ACCESS_KEY` and
  `MINIO_SECRET_KEY`: each seeded document gets a sample file
  (`db/sample_files/sample.pdf` or `sample.jpg`) in the `medvault-documents` bucket,
  which is created if missing. Without `MINIO_ENDPOINT` this step is skipped.

## Run

```bash
cd backend
python -m db.seed_dev
```

Expected output (row counts):

```
users 5 · patient_profiles 3 · caregiver_links 3 · caregiver_permissions 5
institution_connections 5 · documents 4 · data_exports 1 · audit_logs 3
document files 4
```

`institutions` (10) come from migration `0007`, not this script.

## Demo accounts

Every account's password is **`Parola123!`**. You sign in with the phone; the code
goes to the email (open it in Mailpit, http://localhost:8025).

| Person | Role | Phone | Email |
|---|---|---|---|
| Maria Rusu | patient | `+37369000001` | `maria.rusu@example.com` |
| Ion Popa | patient | `+37369000002` | `ion.popa@example.com` |
| Elena Ciobanu | patient | `+37369000003` | `elena.ciobanu@example.com` |
| Andrei Rusu | caregiver (of Maria) | `+37369100001` | `andrei.rusu@example.com` |
| Daniela Munteanu | caregiver (of Ion; pending invite from Maria) | `+37369100002` | `daniela.munteanu@example.com` |

Highlights: Maria has active connections (Timofei Moșneaga, Medpark), a revoked one
(Cardiologie) and 3 documents; Elena has a `no_match` connection; Andrei can view
Maria's prescriptions/analyses/certificates and update her measurement.

## Coherence with the other systems

- Every account has an IDNP (stored encrypted, migration 0014): Maria `2001234567891`,
  Ion `2049011020012`, Elena `2065062800135`, Andrei `2085012000448`, Daniela
  `2090090500513`. The three patients' IDNPs, names and birth dates match the mock's
  fixtures, so connecting a hospital finds their records.
- User/institution ids and the shared dev IDNP (`2001234567891`, Maria) match the
  **mock API** fixtures (`institution_mock/fixtures/`) and the **frontend** mock
  (`frontend/src/mocks/seed.json`), so all three tell the same story.
- Encrypted columns (document titles, tokens) hold **placeholder** bytea — there is
  no crypto util yet.
- Every seeded document points at a real object (`seed/<id>.pdf|jpg`), and its
  `size_bytes`/`sha256` match that file, so `/documents/{id}/original` opens it.
