# S1b — Sign in with OK (Odnoklassniki)

**Code:** `backend/app/auth/oauth.py` (OK.ru client and the mock),
`backend/app/auth/oauth_router.py` (routes), migration `0017_user_identities`.
**Frontend:** *Sign in with OK* on `/login`, *Linked accounts* on `/profile`.

OK is a second way to sign in, next to phone + password + emailed code. A linked OK
account signs you straight in: OK has already checked your password (and its own
two-factor, if you turned it on), so MedVault opens a session with no password and no
emailed code, the way "Sign in with Google" works elsewhere. The password sign-in's rate
limit and lockout still apply. `OK_LOGIN_EMAIL_CODE=true` brings the emailed code back
after OK (the same challenge as `POST /auth/login`, finished by `POST /auth/login/verify`).

OK gives no phone number and no IDNP, so it cannot create a MedVault account on its
own. It can **start** one: an OK account no MedVault account is linked to lands on the
sign-up form, pre-filled with the name and birth date OK shared; the person adds phone,
email, IDNP and a password and is signed in at once, linked to that OK account, with no
emailed code (`OK_SIGNUP_EMAIL_CODE=true` asks for it first). The email is stored but
not proven: migration 0018 marks such an account `external_verified_at` instead of
`email_verified_at`, so whatever needs a proven email (accepting a caregiver invite)
still refuses it. An existing user can also **link** OK from the profile page. Either way,
from then on they can **sign in** with it.

## Linking (signed in)

```mermaid
sequenceDiagram
    autonumber
    actor U as Browser (signed in)
    participant AU as Backend · auth
    participant R as Redis
    participant OK as OK.ru
    participant PG as PostgreSQL

    U->>AU: POST /auth/identities/ok/link (session cookie)
    AU->>R: SET auth_oauth:{state} {mode: link, user_id, sha256(session id)} EX 300
    AU-->>U: {authorize_url}
    U->>OK: connect.ok.ru/oauth/authorize?client_id&scope&redirect_uri&state
    OK-->>U: consent, then 302 to the callback with code + state
    U->>AU: GET /auth/oauth/ok/callback?code&state (session cookie)
    AU->>R: GETDEL auth_oauth:{state} (single use)
    AU->>AU: same session as the one that asked, and still alive?
    AU->>OK: POST api.ok.ru/oauth/token.do (code, client_secret)
    OK-->>AU: access_token
    AU->>OK: GET api.ok.ru/fb.do users.getCurrentUser (signed: sig)
    OK-->>AU: {uid}
    Note right of AU: The token is dropped here.<br/>Only the uid is kept.
    AU->>PG: INSERT user_identities (user_id, 'ok', uid) under RLS
    AU-->>U: 302 /profile?oauth=linked | taken | already_linked | error
```

## Signing in

```mermaid
sequenceDiagram
    autonumber
    actor U as Browser (signed out)
    participant AU as Backend · auth
    participant R as Redis
    participant OK as OK.ru
    participant PG as PostgreSQL

    U->>AU: GET /auth/oauth/ok/login
    AU->>R: SET auth_oauth:{state} {mode: login} EX 300
    AU-->>U: 302 to connect.ok.ru/oauth/authorize
    U->>OK: consent
    OK-->>U: 302 to the callback with code + state
    U->>AU: GET /auth/oauth/ok/callback?code&state
    AU->>R: GETDEL auth_oauth:{state}
    AU->>OK: token.do, then users.getCurrentUser
    OK-->>AU: {uid}
    AU->>PG: auth_lookup_by_identity('ok', uid) (SECURITY DEFINER)
    alt not linked to any account
        AU->>R: SET auth_oauth_signup:{token} {ok uid, name, birthday} EX 900
        AU-->>U: 302 /signup#oauth_signup=token (see "Signing up with OK")
    else account not active
        AU-->>U: 302 /login#oauth=not_linked
    else linked
        AU->>AU: login rate limit + lockout, keyed by the account's phone
        AU->>R: SET session:{id} {user_id}
        AU-->>U: 302 /profile + session cookie (HttpOnly, SameSite=Lax)
        Note over U,AU: With OK_LOGIN_EMAIL_CODE=true instead: 302<br/>/login#challenge=…, then POST /auth/login/verify
    end
```

## Signing up with OK

```mermaid
sequenceDiagram
    autonumber
    actor U as Browser (new user)
    participant AU as Backend · auth
    participant R as Redis
    participant PG as PostgreSQL

    Note over U,AU: Came back from OK with an OK account nobody linked yet
    U->>AU: GET /auth/oauth/signup/{token}
    AU->>R: GET auth_oauth_signup:{token}
    AU-->>U: {first_name, last_name, date_of_birth} to pre-fill (no OK id)
    U->>AU: POST /auth/signup {…, external_signup: token}
    AU->>R: GETDEL auth_oauth_signup:{token} (single use)
    AU->>PG: auth_register_user (pending account)
    alt phone, email or IDNP taken
        AU->>R: put the token back (the form can be corrected)
        AU-->>U: 409
    else created
        AU->>PG: auth_activate_external_user (external_verified_at = now)
        AU->>PG: INSERT user_identities (user_id, 'ok', uid)
        Note right of AU: DEMO_STARTER_DOCUMENTS=true:<br/>11 synthetic documents
        AU-->>U: 201 CurrentUser + session cookie
    end
    Note over U,AU: OK_SIGNUP_EMAIL_CODE=true instead: a code challenge,<br/>and the link is made at POST /auth/signup/verify
```

- The OK id stays on the server behind the token; the browser only sees what it may
  pre-fill, so it can't swap in another OK account.
- The link is made only on the account the sign-up just created. A sign-up that hits
  an existing phone, email or IDNP links nothing, so OK can't be attached to someone
  else's account. Without the code step there is nothing to hide a decoy behind, so it
  answers 409 plainly: someone signed in to OK can learn an identifier is registered,
  at the sign-up rate limit (10 per hour per IP). Accepted for now.
- The name and birth date from OK are only suggestions in the form; the person can
  change them, and they are validated like any sign-up.

## Why it is shaped this way

- **OK replaces the password and the emailed code, at sign-in and at sign-up.** A
  password alone never opens a session (D15), but an OK sign-in is already a full
  sign-in at OK, so asking for a code on top would only repeat it. The trade-offs:
  whoever controls the OK account controls the vault (protect OK with two-factor), and
  an OK account's email is unproven. `OK_LOGIN_EMAIL_CODE` and `OK_SIGNUP_EMAIL_CODE`
  bring the codes back.
- **Accounts are linked, never matched.** An OK profile's name or email never selects
  a MedVault account. A link is made only from a signed-in session, or on a brand-new
  account once its email is confirmed, so controlling an OK account cannot take over
  someone else's vault.
- **The state is bound to the session that asked to link.** A link URL handed to
  another person fails: their browser does not carry the session that started it.
- **We keep only the OK uid.** No tokens, no email; name and birth date only pass
  through to pre-fill a sign-up form for 15 minutes. Nothing medical is ever
  sent to OK. That is why GET_EMAIL (which OK grants only on request) is not needed.
- **The session travels only in the HttpOnly cookie.** Nothing about it is in the URL.
  With the code turned back on, the challenge travels in the URL fragment
  (`#challenge=…`), which never reaches a server log or a Referer header, and the login
  page removes it at once.
- **OK has no PKCE and no OpenID Connect.** The `state` (random, single use, 5-minute
  TTL) and the client secret, which stays on the server, protect the code. The user id
  comes from a signed `users.getCurrentUser` call:
  `sig = md5(sorted "k=v" params + md5(access_token + secret_key))`.

## Setting up a real OK app

1. Sign in to ok.ru and request developer rights, then create an app (type: OAuth
   app). OK emails the **Application ID**, **public key** and **secret key**.
2. Register the redirect URI exactly as `OK_REDIRECT_URI` (default
   `http://localhost:8000/api/v1/auth/oauth/ok/callback`). If OK refuses a localhost
   address, use a tunnel URL and set the same value in `.env`.
3. In `.env`: `OK_PROVIDER=live`, `OK_APP_ID`, `OK_APP_PUBLIC_KEY`, `OK_APP_SECRET_KEY`.
   The scope defaults to `VALUABLE_ACCESS` (`OK_SCOPE`).

Without an app, `OK_PROVIDER=mock` (the default) serves a stand-in consent page at
`/api/v1/dev/oauth/ok/authorize`, where you type any numeric OK id (and, for a new
account, the name and birthday OK would share). It is never
mounted when `APP_ENV=production`.
