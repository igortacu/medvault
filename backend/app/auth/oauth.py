"""External identity providers: "Sign in with OK" (Odnoklassniki / OK.ru) and
"Sign in with Google".

A provider does two things: build the URL that sends the browser to its consent page,
and turn the `code` it sends back into an ExternalProfile: the user's stable id at that
provider (the `subject`), plus name and birth date to pre-fill a new account's sign-up
form. MedVault stores only the id (user_identities, migration 0017); the name and birth
date are offered to the user to confirm and never stored as they came. The access
token is used once and dropped.

Each provider is selected by its own <NAME>_PROVIDER (OK_PROVIDER, GOOGLE_PROVIDER),
the same way EMAIL_PROVIDER picks the mailer. For OK:

* `mock` (default) needs no OK application. Its consent page is served by this
  backend (`GET /api/v1/dev/oauth/ok/authorize`, mounted only outside production)
  and lets the developer type any OK user id. Refused when APP_ENV=production.
* `live` talks to OK.ru. Configured by OK_APP_ID, OK_APP_PUBLIC_KEY,
  OK_APP_SECRET_KEY (all three issued when the app is registered on ok.ru) and
  OK_REDIRECT_URI (registered with the app, must match exactly). OK_SCOPE defaults to
  VALUABLE_ACCESS; GET_EMAIL is never needed since only the uid is read.

OK is OAuth 2.0 without OpenID Connect: there is no ID token, so the user id comes from
the signed REST call `users.getCurrentUser`:

    sig = md5( "k1=v1k2=v2..." (sorted, without access_token) + md5(access_token + secret) )

OK does not support PKCE, so the authorization code is protected by the one-time
`state` (oauth_router.py) and by the client secret, which never leaves the server.
Google (GoogleProvider, below) is OpenID Connect with PKCE. GOOGLE_PROVIDER=mock
(default) serves its own stand-in page at `/api/v1/dev/oauth/google/authorize`;
GOOGLE_PROVIDER=live needs GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET (a "Web
application" OAuth client in Google Cloud) and GOOGLE_REDIRECT_URI, registered with
that client. The scope is `openid profile`: the user id (`sub`) and names, no email.
"""
import base64
import binascii
import hashlib
import json
import os
import re
import time
from dataclasses import dataclass
from datetime import date
from typing import Protocol
from urllib.parse import urlencode, urlsplit

import httpx

OK = "ok"
GOOGLE = "google"
KNOWN_PROVIDERS = (OK, GOOGLE)
_SUBJECT_RES = {
    # OK uids are numeric; mock ones too, so a typo in the dev page cannot reach the DB.
    OK: re.compile(r"^[0-9]{1,32}$"),
    # Google's `sub`: opaque, case-sensitive ASCII (numeric in practice). The column
    # holds 128 characters.
    GOOGLE: re.compile(r"^[A-Za-z0-9_-]{1,128}$"),
}
MOCK_CODE_PREFIX = "mock."


def dev_authorize_path(provider: str) -> str:
    return f"/api/v1/dev/oauth/{provider}/authorize"


DEV_AUTHORIZE_PATH = dev_authorize_path(OK)


@dataclass(frozen=True)
class ExternalProfile:
    subject: str
    first_name: str | None = None
    last_name: str | None = None
    birth_date: date | None = None


def _clean_name(value) -> str | None:
    text = str(value or "").strip()
    return text[:50] or None


def _parse_birthday(value) -> date | None:
    # OK sends YYYY-MM-DD, or only MM-DD when the user hides the year.
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def _profile(raw: dict, provider: str = OK) -> "ExternalProfile":
    return ExternalProfile(
        subject=_valid_subject(raw.get("uid"), provider),
        first_name=_clean_name(raw.get("first_name")),
        last_name=_clean_name(raw.get("last_name")),
        birth_date=_parse_birthday(raw.get("birthday")),
    )


class OAuthError(Exception):
    """The provider refused the code or answered with something unusable. The message
    is for logs only (never contains the code, token or secret)."""


class IdentityProvider(Protocol):
    name: str
    # Whether the provider takes PKCE: the router then keeps a code_verifier with the
    # state and passes its S256 challenge here, and the verifier to fetch_profile.
    pkce: bool

    def authorize_url(self, state: str, code_challenge: str | None = None) -> str: ...

    async def fetch_profile(
        self, client: httpx.AsyncClient, code: str, code_verifier: str | None = None
    ) -> ExternalProfile: ...


def _is_production() -> bool:
    return os.getenv("APP_ENV", "production").lower() == "production"


def redirect_uri(provider: str = OK) -> str:
    return os.getenv(
        f"{provider.upper()}_REDIRECT_URI",
        f"http://localhost:8000/api/v1/auth/oauth/{provider}/callback",
    )


def _valid_subject(value, provider: str = OK) -> str:
    subject = str(value or "")
    if not _SUBJECT_RES[provider].match(subject):
        raise OAuthError("provider returned no usable user id")
    return subject


def ok_signature(params: dict[str, str], access_token: str, secret_key: str) -> str:
    """OK.ru request signature (apiok.ru, "Request signing"). `params` must not
    contain access_token or session_key; they are folded in through the secret."""
    session_secret = hashlib.md5((access_token + secret_key).encode()).hexdigest()
    joined = "".join(f"{k}={params[k]}" for k in sorted(params))
    return hashlib.md5((joined + session_secret).encode()).hexdigest()


@dataclass
class OkProvider:
    app_id: str
    public_key: str
    secret_key: str
    scope: str = "VALUABLE_ACCESS"
    authorize_endpoint: str = "https://connect.ok.ru/oauth/authorize"
    api_base: str = "https://api.ok.ru"
    name: str = OK
    pkce: bool = False

    @classmethod
    def from_env(cls) -> "OkProvider":
        env = {"app_id": "OK_APP_ID", "public_key": "OK_APP_PUBLIC_KEY", "secret_key": "OK_APP_SECRET_KEY"}
        values = {field: os.getenv(var, "") for field, var in env.items()}
        missing = [env[field] for field, value in values.items() if not value]
        if missing:
            raise RuntimeError(f"OK_PROVIDER=live needs {', '.join(missing)}")
        return cls(
            **values,
            scope=os.getenv("OK_SCOPE", "VALUABLE_ACCESS"),
            authorize_endpoint=os.getenv(
                "OK_AUTHORIZE_URL", "https://connect.ok.ru/oauth/authorize"
            ),
            api_base=os.getenv("OK_API_URL", "https://api.ok.ru").rstrip("/"),
        )

    def authorize_url(self, state: str, code_challenge: str | None = None) -> str:
        # OK has no PKCE: code_challenge is never given (pkce = False).
        query = {
            "client_id": self.app_id,
            "scope": self.scope,
            "response_type": "code",
            "redirect_uri": redirect_uri(OK),
            "state": state,
        }
        return f"{self.authorize_endpoint}?{urlencode(query)}"

    async def fetch_profile(
        self, client: httpx.AsyncClient, code: str, code_verifier: str | None = None
    ) -> ExternalProfile:
        try:
            token_response = await client.post(
                f"{self.api_base}/oauth/token.do",
                data={
                    "code": code,
                    "client_id": self.app_id,
                    "client_secret": self.secret_key,
                    "redirect_uri": redirect_uri(OK),
                    "grant_type": "authorization_code",
                },
            )
            token_body = token_response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise OAuthError(f"token exchange failed: {type(exc).__name__}") from None
        access_token = token_body.get("access_token") if isinstance(token_body, dict) else None
        if token_response.status_code != 200 or not access_token:
            raise OAuthError(f"token exchange refused (HTTP {token_response.status_code})")

        params = {
            "application_key": self.public_key,
            "method": "users.getCurrentUser",
            "fields": "uid,first_name,last_name,birthday",
            "format": "json",
        }
        params["sig"] = ok_signature(params, access_token, self.secret_key)
        params["access_token"] = access_token
        try:
            user_response = await client.get(f"{self.api_base}/fb.do", params=params)
            user = user_response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise OAuthError(f"users.getCurrentUser failed: {type(exc).__name__}") from None
        if not isinstance(user, dict) or "error_code" in user:
            code_ = user.get("error_code") if isinstance(user, dict) else None
            raise OAuthError(f"users.getCurrentUser refused (error_code {code_})")
        return _profile(user)


GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")
# Clock difference tolerated when checking the ID token's lifetime.
_ID_TOKEN_LEEWAY = 60


def _b64url_json(part: str) -> dict:
    raw = base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("not a JSON object")
    return value


def id_token_claims(id_token: str, client_id: str, issuers: tuple[str, ...]) -> dict:
    """The claims of an ID token received straight from the provider's token endpoint.

    The signature is not checked: OpenID Connect Core 3.1.3.7 (6) lets the TLS
    connection to the token endpoint, which this server made itself with the client
    secret, stand in for it. What is checked is that the token is meant for this
    client (aud, azp), comes from the expected issuer and is still valid."""
    try:
        _, payload, _ = id_token.split(".")
        claims = _b64url_json(payload)
    except (ValueError, binascii.Error):
        raise OAuthError("unreadable ID token") from None
    if claims.get("iss") not in issuers:
        raise OAuthError("ID token from an unexpected issuer")
    audience = claims.get("aud")
    audiences = audience if isinstance(audience, list) else [audience]
    if client_id not in audiences:
        raise OAuthError("ID token meant for another client")
    if claims.get("azp", client_id) != client_id:
        raise OAuthError("ID token issued to another party")
    now = time.time()
    exp, iat = claims.get("exp"), claims.get("iat", now)
    if not isinstance(exp, (int, float)) or exp + _ID_TOKEN_LEEWAY < now:
        raise OAuthError("ID token expired")
    if not isinstance(iat, (int, float)) or iat - _ID_TOKEN_LEEWAY > now:
        raise OAuthError("ID token issued in the future")
    return claims


@dataclass
class GoogleProvider:
    """Sign in with Google: OpenID Connect authorization code flow with PKCE (S256).

    The user id is the ID token's `sub`; given_name and family_name pre-fill a new
    account's sign-up form. Google shares no birth date without an extra sensitive
    scope, so none is asked for. The access token is never used."""

    client_id: str
    client_secret: str
    scope: str = "openid profile"
    authorize_endpoint: str = "https://accounts.google.com/o/oauth2/v2/auth"
    token_endpoint: str = "https://oauth2.googleapis.com/token"
    name: str = GOOGLE
    pkce: bool = True

    @classmethod
    def from_env(cls) -> "GoogleProvider":
        env = {"client_id": "GOOGLE_CLIENT_ID", "client_secret": "GOOGLE_CLIENT_SECRET"}
        values = {field: os.getenv(var, "") for field, var in env.items()}
        missing = [env[field] for field, value in values.items() if not value]
        if missing:
            raise RuntimeError(f"GOOGLE_PROVIDER=live needs {', '.join(missing)}")
        return cls(**values, scope=os.getenv("GOOGLE_SCOPE", "openid profile"))

    def authorize_url(self, state: str, code_challenge: str | None = None) -> str:
        if not code_challenge:
            raise OAuthError("Google sign-in needs a PKCE challenge")
        query = {
            "client_id": self.client_id,
            "redirect_uri": redirect_uri(GOOGLE),
            "response_type": "code",
            "scope": self.scope,
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            # Let a person with several Google accounts pick the right one.
            "prompt": "select_account",
        }
        return f"{self.authorize_endpoint}?{urlencode(query)}"

    async def fetch_profile(
        self, client: httpx.AsyncClient, code: str, code_verifier: str | None = None
    ) -> ExternalProfile:
        if not code_verifier:
            raise OAuthError("missing PKCE verifier")
        try:
            response = await client.post(
                self.token_endpoint,
                data={
                    "code": code,
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "redirect_uri": redirect_uri(GOOGLE),
                    "grant_type": "authorization_code",
                    "code_verifier": code_verifier,
                },
            )
            body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise OAuthError(f"token exchange failed: {type(exc).__name__}") from None
        id_token = body.get("id_token") if isinstance(body, dict) else None
        if response.status_code != 200 or not isinstance(id_token, str):
            raise OAuthError(f"token exchange refused (HTTP {response.status_code})")
        claims = id_token_claims(id_token, self.client_id, GOOGLE_ISSUERS)
        return ExternalProfile(
            subject=_valid_subject(claims.get("sub"), GOOGLE),
            first_name=_clean_name(claims.get("given_name")),
            last_name=_clean_name(claims.get("family_name")),
        )


@dataclass
class MockProvider:
    """Stands in for a provider in development and tests. Its consent page lives on
    this backend; the code it hands back carries the profile itself (`mock.<uid>`, or
    `mock.<base64url JSON>` with names and birthday), so no network call is made."""

    name: str = OK
    pkce: bool = False

    def authorize_url(self, state: str, code_challenge: str | None = None) -> str:
        parts = urlsplit(redirect_uri(self.name))
        query = urlencode({"state": state, "redirect_uri": redirect_uri(self.name)})
        return f"{parts.scheme}://{parts.netloc}{dev_authorize_path(self.name)}?{query}"

    async def fetch_profile(
        self, client: httpx.AsyncClient, code: str, code_verifier: str | None = None
    ) -> ExternalProfile:
        if not code.startswith(MOCK_CODE_PREFIX):
            raise OAuthError("not a mock code")
        body = code[len(MOCK_CODE_PREFIX):]
        if body.isdigit():
            return ExternalProfile(subject=_valid_subject(body, self.name))
        try:
            raw = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        except (binascii.Error, ValueError):
            raise OAuthError("unreadable mock code") from None
        if not isinstance(raw, dict):
            raise OAuthError("unreadable mock code")
        return _profile(raw, self.name)


# The OK stand-in, by its original name.
MockOkProvider = MockProvider


def mock_code(profile: dict) -> str:
    """The code the mock consent page hands back for `profile` (uid, names, birthday)."""
    raw = json.dumps(profile, separators=(",", ":")).encode()
    return MOCK_CODE_PREFIX + base64.urlsafe_b64encode(raw).decode().rstrip("=")


def provider_mode(provider: str) -> str:
    """`mock` or `live`, from <NAME>_PROVIDER (OK_PROVIDER, GOOGLE_PROVIDER)."""
    return os.getenv(f"{provider.upper()}_PROVIDER", "mock").lower()


def ok_mode() -> str:
    return provider_mode(OK)


def enabled_providers() -> list[str]:
    """Providers offered on the sign-in page, in the order OAUTH_PROVIDERS lists them
    (comma separated, default "ok"; "ok,google" offers both). An empty value turns
    external sign-in off; unknown names are ignored."""
    raw = os.getenv("OAUTH_PROVIDERS", OK)
    names = [p.strip().lower() for p in raw.split(",")]
    return list(dict.fromkeys(p for p in names if p in KNOWN_PROVIDERS))


_LIVE_PROVIDERS: dict = {OK: OkProvider, GOOGLE: GoogleProvider}


def get_provider(name: str) -> IdentityProvider | None:
    if name not in enabled_providers():
        return None
    mode = provider_mode(name)
    if mode == "mock":
        if _is_production():
            raise RuntimeError(
                f"{name.upper()}_PROVIDER=mock is not allowed when APP_ENV=production"
            )
        return MockProvider(name=name, pkce=name == GOOGLE)
    if mode == "live":
        return _LIVE_PROVIDERS[name].from_env()
    raise RuntimeError(f"Unknown {name.upper()}_PROVIDER '{mode}'")


def mock_enabled(provider: str | None = None) -> bool:
    """Whether the dev consent page serves `provider` (any provider when None)."""
    if _is_production():
        return False
    names = [provider] if provider else KNOWN_PROVIDERS
    return any(p in enabled_providers() and provider_mode(p) == "mock" for p in names)
