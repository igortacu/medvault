# Testing "Sign in with OK" (Odnoklassniki)

You don't need an OK account to test this feature. The default setting,
`OK_PROVIDER=mock`, replaces OK's consent page with a stand-in page served by the
backend, where you type any OK user ID. Everything after that page is the same code
the real OK path runs: the one-time `state`, the pre-filled sign-up, the linked
account and signing straight in.

How it works, and why it is built this way: [architecture/flow_login_ok.md](architecture/flow_login_ok.md).

## What the feature does

- **Sign up with OK.** The OK button sends you to OK. When you come back, the sign-up
  form already has your name and birth date. You add phone, email, IDNP and a password
  once, and you are in. There is no emailed code. Your account is linked to that OK
  account and starts with 11 synthetic demo documents.
- **Sign in with OK.** Next time, the OK button takes you straight into the app, with no
  password and no code.
- **Link OK to an existing account.** Go to *Profile → Linked accounts*.
- Signing up and signing in with phone + password still use the emailed code.

## 1. Start the app in mock mode

1. Follow the main [README](../README.md#with-docker-recommended): copy `.env.example`
   to `.env` and fill in the passwords and keys.
2. Make sure `.env` has the mock provider. This is the default in `.env.example`.

   ```
   OAUTH_PROVIDERS=ok
   OK_PROVIDER=mock
   ```

3. From the repo root, run `docker compose up --build`, then open
   http://localhost:5173.

The mock page only exists when `APP_ENV` is not `production`. `.env.example` sets
`APP_ENV=development`.

## 2. Sign up with OK

1. On the start screen, click **Sign in with OK** (Romanian: *Conectare cu OK*).
2. You land on **Mock OK.ru**. It plays the part of OK. Fill in:
   - **OK user id:** any digits, e.g. `910000000001`. Each new number is a new OK
     account. Remember it, because you sign in with it later.
   - **First name, last name, birthday:** what OK would share, e.g. `Ion`,
     `Popescu`, `1990-05-15`.

   Click **Allow**.
3. The sign-up form opens with your name and birth date filled in. Add details that
   no other account uses:
   - **Phone:** `+373` and 8 digits, e.g. `+37369555001`. The demo accounts use
     `+37369000001`–`08` and `+37369100001`–`02`.
   - **Email:** any address, e.g. `ion.ok@example.com`. Nothing is sent to it.
   - **IDNP:** 13 digits with a valid check digit. You can use `2003005123453`,
     `2003005123464`, `2003005123475` or `2004007123454`.
   - **Password:** e.g. `Parola123!`.
4. Click **Create account**. You go straight to your profile, with no code to enter:
   - *Linked accounts* shows **OK (Odnoklassniki)**;
   - the tabs (Diagnoses, Prescriptions, Certificates, Other medical information) hold
     11 synthetic documents printed with your name;
   - open any document to see its original PDF or photo;
   - Mailpit (http://localhost:8025) has received nothing.

## 3. Sign in with OK

1. Log out with the exit icon next to your name, bottom left.
2. Click **Sign in with OK**, enter the **same OK user id** as before, and click
   **Allow**.
3. You go straight to your profile.

A different OK user id opens a new sign-up instead, because that OK account is not
linked to anyone yet.

## 4. Link OK to an account you already have

1. Sign in as a demo account: phone `+37369000001`, password `Parola123!`. The code is
   in Mailpit.
2. Go to *Profile → Linked accounts → Link*. On the mock page enter a fresh OK user id
   and click **Allow**. The profile now shows OK as linked.
3. Log out, click **Sign in with OK** and enter that id. You land in Maria Rusu's
   vault.
4. **Unlink** on the same card removes the link. After that, the id starts a sign-up
   again.

## 5. Things that should fail politely

| Try this | Expected |
|---|---|
| Click **Deny** on the mock page | Back on the sign-in page: *signing in with OK was cancelled* |
| Sign up with OK using a phone, email or IDNP that is already registered | The form says such an account already exists, and you can correct it without going through OK again |
| Wait more than 15 minutes on the pre-filled form, then submit | A message says the OK hand-off expired; you can still create the account without OK |
| Link an OK id that is already linked to another account | Profile shows *already linked to another MedVault account* |
| Open the mock page link twice (browser back, then Allow again) | *expired*: every `state` works once |

## 6. Settings

All of these go in `.env`. Run `docker compose up -d backend` after changing them.

| Variable | Default | Effect |
|---|---|---|
| `OAUTH_PROVIDERS` | `ok` | Leave it empty to hide the OK button |
| `OK_PROVIDER` | `mock` | `mock`: the stand-in page. `live`: the real OK.ru, which needs the `OK_APP_*` keys |
| `OK_LOGIN_EMAIL_CODE` | `false` | `true`: also ask for the emailed code after signing in with OK |
| `OK_SIGNUP_EMAIL_CODE` | `false` | `true`: a sign-up started with OK confirms the email with a code first |
| `DEMO_STARTER_DOCUMENTS` | `true` in Docker | Gives every new OK account 11 synthetic documents. Never active when `APP_ENV=production` |

## 7. With the real OK.ru (optional)

To test against the real OK you need your **own** OK app. The project's keys are
secret: they live only in the owner's `.env` and are never committed.

1. Sign in to ok.ru, open https://ok.ru/devaccess to get developer rights, then create
   an app at https://ok.ru/app/setup with type *OAuth*.
2. Set the redirect URI to `http://localhost:8000/api/v1/auth/oauth/ok/callback`,
   exactly. OK then emails you the **Application ID**, **public key** and **secret
   key**.
3. In `.env`:

   ```
   OK_PROVIDER=live
   OK_APP_ID=...
   OK_APP_PUBLIC_KEY=...
   OK_APP_SECRET_KEY=...
   ```

4. Run `docker compose up -d backend`. The OK button now opens connect.ok.ru, and you
   sign in with your real OK account. The rest is the same as sections 2–4.

## 8. Automated tests

```bash
cd backend && PYTHONPATH="..:." python -m pytest tests/test_external_signin.py   # Windows PowerShell: $env:PYTHONPATH="..;."
cd frontend && npx vitest run src/api/identityService.test.ts
```

The backend tests cover:
- the OK request signature, against a fake OK.ru;
- the single-use `state`;
- linking and refusing to link;
- the pre-filled sign-up, with and without the emailed code;
- the starter documents;
- lockouts.

## Starting over

- **Free an OK id:** unlink it under *Profile → Linked accounts*.
- **Wipe all test accounts:** run `docker compose down -v`, then `docker compose up --build`.
  This deletes the whole local database and its files, and recreates the demo accounts.
