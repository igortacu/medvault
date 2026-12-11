# S1c — Sign in with Google

**Code:** `backend/app/auth/oauth.py` (`GoogleProvider` and the shared mock),
`backend/app/auth/oauth_router.py` (routes, shared with OK).
**Frontend:** *Sign in with Google* on `/login` and the start screen, *Linked accounts*
on `/profile`. **Tests:** `backend/tests/test_google_signin.py`.

Google is a second external provider next to OK. It runs the **same flows** as
[Sign in with OK](flow_login_ok.md): linking from a signed-in session, signing in with
a linked account (no password, no emailed code), and starting a sign-up when no
MedVault account is linked yet. The same rules apply: accounts are linked, never
matched on the provider's data; the `state` is random, single use and expires in 5
minutes; a link is bound to the session that asked for it; only the provider's user
id is stored (`user_identities`, provider `google`). This page lists only what differs.

## What differs from OK

| | OK | Google |
|---|---|---|
| Protocol | OAuth 2.0, user id from the signed `users.getCurrentUser` call | OpenID Connect: user id is the ID token's `sub` |
| PKCE | not supported | **S256**: the `code_verifier` stays with the state in Redis; only its hash goes to Google |
| Scope | `VALUABLE_ACCESS` | `openid profile` (no email, no birth date) |
| Sign-up pre-fill | name and birth date | name only (a birth date would need an extra, sensitive scope) |
| Settings | `OK_PROVIDER`, `OK_APP_*`, `OK_REDIRECT_URI` | `GOOGLE_PROVIDER`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` |
| Emailed code switches | `OK_LOGIN_EMAIL_CODE`, `OK_SIGNUP_EMAIL_CODE` | `GOOGLE_LOGIN_EMAIL_CODE`, `GOOGLE_SIGNUP_EMAIL_CODE` |

```mermaid
sequenceDiagram
    autonumber
    actor U as Browser
    participant AU as Backend · auth
    participant R as Redis
    participant G as Google

    U->>AU: GET /auth/oauth/google/login
    AU->>R: SET auth_oauth:{state} {mode, provider, code_verifier} EX 300
    AU-->>U: 302 accounts.google.com/o/oauth2/v2/auth?…&code_challenge=S256(verifier)
    U->>G: consent
    G-->>U: 302 /auth/oauth/google/callback?code&state
    U->>AU: GET /auth/oauth/google/callback?code&state
    AU->>R: GETDEL auth_oauth:{state}
    AU->>G: POST oauth2.googleapis.com/token (code, client_secret, code_verifier)
    G-->>AU: id_token
    AU->>AU: check iss, aud, azp, exp, iat; read sub
    Note right of AU: Then exactly as for OK:<br/>link, sign in, or pre-filled sign-up
```

## Why the ID token's signature is not checked

The ID token comes straight from Google's token endpoint, over a TLS connection this
server opened itself and authenticated with the client secret. OpenID Connect Core
§3.1.3.7 (6) allows the TLS server validation to stand in for the signature check in
exactly this case. The claims are still checked: issuer
(`https://accounts.google.com`), audience and authorized party (our client id), and
that the token is not expired or issued in the future. This keeps the backend free
of a JWT library and of fetching Google's signing keys.

## Setting up a real Google client

1. In [Google Cloud Console](https://console.cloud.google.com/), create or pick a
   project, then set up the **OAuth consent screen** (type *External*; while it is in
   *Testing*, add the Google accounts that may sign in as test users).
2. **APIs & Services → Credentials → Create credentials → OAuth client ID**, type
   *Web application*. Add the authorized redirect URI exactly as `GOOGLE_REDIRECT_URI`
   (default `http://localhost:8000/api/v1/auth/oauth/google/callback`; Google accepts
   `localhost`).
3. In `.env`: `GOOGLE_PROVIDER=live`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and
   `google` in `OAUTH_PROVIDERS` (e.g. `ok,google`). Restart the backend.

Without a client, `GOOGLE_PROVIDER=mock` (the default) serves a stand-in consent page
at `/api/v1/dev/oauth/google/authorize`, where you type any Google user id and the
names Google would share. Like OK's, it is never mounted when `APP_ENV=production`,
and `mock` is refused there.

## Trying it in mock mode

Follow [TESTING_OK_SIGNIN.md](../TESTING_OK_SIGNIN.md) with the **Sign in with
Google** button instead. On the *Mock Google* page any letters, digits, `-` or `_`
work as the user id (e.g. `100000000000000000001`); there is no birthday field, so the
sign-up form asks for the birth date.
