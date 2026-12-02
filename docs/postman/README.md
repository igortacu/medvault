# Postman collection

`medvault.postman_collection.json` runs the normal MedVault flow against the local Docker
stack, using the same `/api/v1` URLs as the web app.

1. Start the stack: `docker compose up --build` (from the repository root).
2. In Postman: **Import** → pick `medvault.postman_collection.json`.
3. Run the folders in order (or the whole collection in the **Runner**). Postman keeps the
   `session_id` cookie between requests, like a browser.

| Folder | What it shows |
|---|---|
| 0 · Health | The API is up. |
| 1 · Sign up | A new patient signs up **with an IDNP** (fresh valid one each run); an IDNP with a wrong control digit is rejected; the code is read from Mailpit; `/users/me` shows the IDNP masked. |
| 2 · Sign in | Phone + password, then the emailed code (demo patient Maria Rusu). |
| 3 · Profile | Read and update weight/height. |
| 4 · Connect hospitals | Sending any IDNP from the client is rejected (`422`); connecting uses the account's own IDNP, name and birth date; the OAuth redirects are followed to the end. |
| 5 · Records and filters | Every category and filter, with a check that the URL carries no user or patient id. |
| 6 · Upload | Multipart upload of `backend/db/sample_files/sample.pdf`, then open it. |
| 7 · Export | Request a PDF export, poll, download. |
| 8 · Disconnect | Revoke a hospital connection. |
| 9 · Caregiver | Maria invites Ion Popa; Ion sees the invite, accepts, opens Maria's vault (stored in the session), reads what is shared and gets `403` for what is not; signs out, `401` afterwards. |

Variables (collection level): `baseUrl` (`http://localhost:8000/api/v1`), `mailpit`
(`http://localhost:8025`), the demo phones and the shared password `Parola123!`.

Notes:

- Sign-in codes come from Mailpit's newest message, so run one sign-in at a time.
- If the upload cannot find the file, select `backend/db/sample_files/sample.pdf` in the
  request's **Body** tab (Postman resolves file paths from its working directory).
- The last OAuth redirect lands on the frontend (`localhost:5173`); the connection is
  already active by then, so an error on that last hop does not matter.
- Folder 9 can be re-run: it first removes the previous invite to Ion.
- Sign-in is rate limited (5 per 15 minutes per account). One run signs in each person
  once; running the whole collection more than about four times in 15 minutes gets `429`.
