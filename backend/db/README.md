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
users 6 · patient_profiles 4 · caregiver_links 7 · caregiver_permissions 17
institution_connections 7 · documents 16 · data_exports 1 · audit_logs 9
document files 16
```

`institutions` (10) come from migration `0007`, not this script.

## Demo accounts

Every account's password is **`Parola123!`**. You sign in with the phone; the code
goes to the email (open it in Mailpit, http://localhost:8025).

| Person | Role | Phone | Email |
|---|---|---|---|
| Maria Rusu | patient **and** caregiver (of Ion, Elena, Martin) — showcase account | `+37369000001` | `maria.rusu@example.com` |
| Ion Popa | patient | `+37369000002` | `ion.popa@example.com` |
| Elena Ciobanu | patient (former caregiver of Maria, revoked) | `+37369000003` | `elena.ciobanu@example.com` |
| Martin Rusu | patient | `+37369000004` | `martin.rusu@example.com` |
| Andrei Rusu | caregiver (of Maria) | `+37369100001` | `andrei.rusu@example.com` |
| Daniela Munteanu | caregiver (of Ion; pending invite from Maria) | `+37369100002` | `daniela.munteanu@example.com` |

### Maria Rusu: one account for (almost) everything

- **Her own vault:** documents in all five document categories (one uploaded by her
  caregiver Andrei), measurements, a ready export, active connections (Timofei
  Moșneaga, Medpark) and a revoked one (Cardiologie).
- **Her caregivers:** Andrei (active), Daniela (pending invite), Elena (revoked).
- **People she cares for** (switch vault to see them):
  - **Ion Popa:** broad access. Every category, originals, export and upload on
    analyses/prescriptions; he has a document uploaded by Maria.
  - **Elena Ciobanu:** narrow access. Analyses only, view only; her prescription
    stays hidden (403).
  - **Martin Rusu:** medium access. Diagnoses and analyses with originals,
    prescriptions and patient info view-only.

Not covered by seed data: an *incoming* pending invite (no endpoint lists invites
sent to you yet), and working institution records. The mock API keeps its tokens
in memory, so seeded connections hold placeholder tokens; to see real records,
connect through the app with IDNP `2001234567890` (Maria) or `0798727493313` (Martin).
Elena has a `no_match` connection.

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
