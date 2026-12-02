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
  `MINIO_SECRET_KEY`: each seeded document gets its own synthetic original in the
  `medvault-documents` bucket (created if missing), rendered by `synthetic_docs.py`
  from what the document says. Without `MINIO_ENDPOINT` this step is skipped.

## Run

```bash
cd backend
python -m db.seed_dev
```

Expected output (row counts):

```
users 9 · patient_profiles 7 · caregiver_links 4 · caregiver_permissions 7
institution_connections 5 · documents 27 · data_exports 1 · audit_logs 3
document files 27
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
| Ana Lungu | patient (OCR demo) | `+37369000004` | `ana.lungu@example.com` |
| Sergiu Ceban | patient | `+37369000005` | `sergiu.ceban@example.com` |
| Olga Petrova | patient (documents in Russian) | `+37369000006` | `olga.petrova@example.com` |
| Natalia Grosu | patient | `+37369000007` | `natalia.grosu@example.com` |
| Andrei Rusu | caregiver (of Maria) | `+37369100001` | `andrei.rusu@example.com` |
| Daniela Munteanu | caregiver (of Ion and Olga; pending invite from Maria) | `+37369100002` | `daniela.munteanu@example.com` |

Highlights: Maria has active connections (Timofei Moșneaga, Medpark), a revoked one
(Cardiologie) and 6 documents; Elena has a `no_match` connection; Andrei can view
Maria's prescriptions/analyses/certificates and update her measurement.

## Seeded documents

27 self-uploaded documents across all seven patients (`seed_documents.py`), 3–6 each,
in every category. Their originals come in three forms, like real uploads:

- **text PDFs** — lab results, certificates, diagnosis notes, discharge summaries;
- **scanned PDFs** (image only, no text layer) — an ECG, a discharge summary, lab results;
- **phone photos (JPEG)** — prescriptions and pharmacy receipts (*bon fiscal*), tilted
  and shadowed like a picture of a printout.

Olga's documents are in Russian. All people, staff and values are invented. Titles are
encrypted with `METADATA_ENCRYPTION_KEYS` like real uploads, so the lists show them.

`python -m db.make_ocr_demo ../demo/ocr` writes the OCR demo files (Ana's documents
that are *not* in her vault yet) — see `demo/ocr/README.md`.

## Coherence with the other systems

- User/institution ids and the shared dev IDNP (`2001234567890`, Maria) match the
  **mock API** fixtures (`institution_mock/fixtures/`) and the **frontend** mock
  (`frontend/src/mocks/seed.json`), so all three tell the same story.
- Institution tokens hold **placeholder** bytea; document titles are really encrypted
  (a placeholder only when no metadata key is configured).
- Every seeded document points at a real object (`seed/<id>.pdf|jpg`), and its
  `size_bytes`/`sha256` match that file, so `/documents/{id}/original` opens it.
