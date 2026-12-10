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
users 10 · patient_profiles 8 · caregiver_links 8 · caregiver_permissions 19
institution_connections 7 · documents 46 · data_exports 1 · audit_logs 9
document files 46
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
| Ana Lungu | patient (OCR demo) | `+37369000005` | `ana.lungu@example.com` |
| Sergiu Ceban | patient | `+37369000006` | `sergiu.ceban@example.com` |
| Olga Petrova | patient (documents in Russian) | `+37369000007` | `olga.petrova@example.com` |
| Natalia Grosu | patient | `+37369000008` | `natalia.grosu@example.com` |
| Andrei Rusu | caregiver (of Maria) | `+37369100001` | `andrei.rusu@example.com` |
| Daniela Munteanu | caregiver (of Ion and Olga; pending invite from Maria) | `+37369100002` | `daniela.munteanu@example.com` |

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

## Starter documents for new OK accounts

Not part of this script: with `DEMO_STARTER_DOCUMENTS=true` (on by default in
docker-compose, never when `APP_ENV=production`), an account created through *Sign up
with OK* gets 11 synthetic documents right away, in every tab, printed with its own
name and birth date (`starter_documents.py`, stored by `app/auth/demo_vault.py`).

## Seeded documents

46 self-uploaded documents across all eight patients (`seed_documents.py`), 5–8 each,
with something in every tab for every patient: the 16 of the Maria showcase, more for Maria and Elena, and those
of the OCR demo patients (Ana, Sergiu, Olga, Natalia). Their originals come in three forms, like real uploads:

- **text PDFs** — lab results, certificates, diagnosis notes, discharge summaries;
- **scanned PDFs** (image only, no text layer) — an ECG, a discharge summary, lab results;
- **phone photos (JPEG)** — prescriptions and pharmacy receipts (*bon fiscal*), tilted
  and shadowed like a picture of a printout.

Olga's documents are in Russian. All people, staff and values are invented. Titles are
encrypted with `METADATA_ENCRYPTION_KEYS` like real uploads, so the lists show them.

`python -m db.make_ocr_demo ../demo/ocr` writes the OCR demo files (Ana's documents
that are *not* in her vault yet) — see `demo/ocr/README.md`.

## Coherence with the other systems

- Every account has an IDNP (stored encrypted, migration 0014): Maria `2001234567891`,
  Ion `2049011020012`, Elena `2065062800135`, Martin `0798727493313`, Andrei
  `2085012000448`, Daniela `2090090500513`. The first patients' IDNPs, names and birth
  dates match the mock's fixtures, so connecting a hospital finds their records. Ana
  `2009876543217` (printed on her demo/ocr documents), Sergiu `2072081500120`, Olga
  `2004567890120` and Natalia `2095022100340` are known to no institution.
- User/institution ids and the shared dev IDNP (`2001234567891`, Maria) match the
  **mock API** fixtures (`institution_mock/fixtures/`) and the **frontend** mock
  (`frontend/src/mocks/seed.json`), so all three tell the same story.
- Institution tokens hold **placeholder** bytea; document titles are really encrypted
  (a placeholder only when no metadata key is configured).
- Every seeded document points at a real object (`seed/<id>.pdf|jpg`), and its
  `size_bytes`/`sha256` match that file, so `/documents/{id}/original` opens it.
