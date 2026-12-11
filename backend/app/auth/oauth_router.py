"""Sign in with an external identity provider (OK.ru, Google), and linking one to an
account. The flows below are written for OK; every provider follows them, each with
its own callback URL and its own <NAME>_LOGIN_EMAIL_CODE / <NAME>_SIGNUP_EMAIL_CODE.

Two flows share one callback URL per provider (the only one registered with it):

* link  (signed in)  POST /auth/identities/{provider}/link -> authorize_url
                     browser -> OK consent -> callback -> row in user_identities
* login (signed out) GET  /auth/oauth/{provider}/login     -> 302 to OK consent
                     browser -> OK consent -> callback -> signed in (session cookie),
                     or, for an OK account no MedVault account is linked to yet,
                     the sign-up form pre-filled from OK (see "Sign up with OK")

Signing in with OK trusts OK's own sign-in (its password and two-factor) and opens a
session straight away, the way "Sign in with Google" sites work: no emailed code.
Product decision (2026-12-07); the trade-off is that whoever controls the OK account
controls the vault. OK_LOGIN_EMAIL_CODE=true restores the emailed code after OK, the
same challenge as `POST /auth/login`, finished by `POST /auth/login/verify`. Either
way the password sign-in's rate limit and lockout apply, keyed by the account's phone.
Signing UP with OK needs no emailed code either (product decision, 2026-12-10): the
person completes the form (phone, email, IDNP, password) and is signed in, linked to
that OK account; the email is kept but not proven (migration 0018).
OK_SIGNUP_EMAIL_CODE=true brings the code back for sign-up.

Accounts are never matched on the provider's data, so a provider account can't take
over a MedVault account: a link is made from a signed-in session, or on a brand-new
account created by the sign-up that started from that OK account. The `state` is random,
single use (GETDEL), expires in OAUTH_STATE_TTL seconds and, for a link, is bound to
the session that started it. The browser lands on the callback, so every outcome is a
redirect to the frontend with a short result word, never a JSON error.
"""
import base64
import hashlib
import json
import logging
import os
import secrets
from datetime import date, datetime
from html import escape
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError

from app.audit.logger import write_audit_log
from app.auth import challenges, mailer, oauth, throttle
from app.auth.dependencies import RequestContext, get_request_context
from app.database import get_session_factory, redis_client
from app.models.identity import UserIdentity
from app.security import rate_limit

router = APIRouter(tags=["auth"])
dev_router = APIRouter(prefix="/dev", tags=["dev"])
log = logging.getLogger("medvault.auth.oauth")
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")

# Long enough to sign in at the provider first, short enough to be useless if stolen.
OAUTH_STATE_TTL = 5 * 60
_STATE_PREFIX = "auth_oauth:"
# Time to fill in the rest of the sign-up form after coming back from OK.
PENDING_SIGNUP_TTL = 15 * 60
_PENDING_PREFIX = "auth_oauth_signup:"
# Between "sign-up sent" and "email code confirmed"; outlives any sign-up challenge.
_LINK_ON_VERIFY_PREFIX = "auth_oauth_link_on_verify:"
_LINK_ON_VERIFY_TTL = challenges.CODE_TTL_SECONDS * (challenges.MAX_RESENDS + 2)


class ProvidersResponse(BaseModel):
    providers: list[str]


class AuthorizeResponse(BaseModel):
    authorize_url: str


class IdentityResponse(BaseModel):
    provider: str
    linked_at: datetime


class PendingSignupResponse(BaseModel):
    """What OK told us, offered to pre-fill the sign-up form. The user can change it."""

    provider: str
    first_name: str | None
    last_name: str | None
    date_of_birth: date | None


async def get_http_client():
    async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
        yield client


def _provider_or_404(name: str) -> oauth.IdentityProvider:
    provider = oauth.get_provider(name.lower())
    if provider is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown sign-in provider")
    return provider


async def _audit(action: str, outcome: str, user_id: str | None, provider: str) -> None:
    async with get_session_factory()() as db:
        await write_audit_log(
            db,
            actor_user_id=user_id,
            subject_patient_id=user_id,
            action=action,
            resource_type="user_identity",
            resource_id=user_id,
            outcome=outcome,
            metadata={"provider": provider},
        )
        await db.commit()


async def _new_state(payload: dict) -> str:
    state = secrets.token_urlsafe(32)
    await redis_client.set(_STATE_PREFIX + state, json.dumps(payload), ex=OAUTH_STATE_TTL)
    return state


async def _authorize_url(idp: oauth.IdentityProvider, payload: dict) -> str:
    """A fresh state for `payload`, and the provider URL that carries it. With PKCE
    the code_verifier stays with the state in Redis; only its S256 hash leaves."""
    challenge = None
    if idp.pkce:
        verifier = secrets.token_urlsafe(64)
        payload = {**payload, "code_verifier": verifier}
        digest = hashlib.sha256(verifier.encode()).digest()
        challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    state = await _new_state(payload)
    return idp.authorize_url(state, challenge)


def _known(provider: str) -> str | None:
    provider = provider.lower()
    return provider if provider in oauth.KNOWN_PROVIDERS else None


def _to_login(provider: str | None = None, **fragment: str) -> RedirectResponse:
    # A fragment never reaches a server log or a Referer header, which matters for
    # the challenge id. `provider` names the provider in the message the page shows.
    if provider:
        fragment["provider"] = provider
    return RedirectResponse(f"{FRONTEND_URL}/login#{urlencode(fragment)}", status_code=302)


def _to_signup(token: str, provider: str) -> RedirectResponse:
    fragment = urlencode({"oauth_signup": token, "provider": provider})
    return RedirectResponse(f"{FRONTEND_URL}/signup#{fragment}", status_code=302)


def _to_profile(result: str, provider: str | None = None) -> RedirectResponse:
    query = {"oauth": result, **({"provider": provider} if provider else {})}
    return RedirectResponse(f"{FRONTEND_URL}/profile?{urlencode(query)}", status_code=302)


# --- Which providers the sign-in page offers ---------------------------------
@router.get("/auth/oauth/providers", response_model=ProvidersResponse)
async def providers() -> ProvidersResponse:
    return ProvidersResponse(providers=oauth.enabled_providers())


# --- Sign in ------------------------------------------------------------------
@router.get("/auth/oauth/{provider}/login")
async def oauth_login(provider: str, request: Request) -> RedirectResponse:
    idp = _provider_or_404(provider)
    await throttle.hit(
        f"auth:oauth:start:{rate_limit.client_ip(request)}", limit=30, window_seconds=15 * 60
    )
    url = await _authorize_url(idp, {"mode": "login", "provider": idp.name})
    return RedirectResponse(url, status_code=302)


# --- Link (signed in) ---------------------------------------------------------
@router.post("/auth/identities/{provider}/link", response_model=AuthorizeResponse)
async def link_identity(
    provider: str,
    request: Request,
    ctx: RequestContext = Depends(get_request_context),
) -> AuthorizeResponse:
    idp = _provider_or_404(provider)
    await throttle.hit(f"auth:oauth:link:{ctx.user_id}", limit=10, window_seconds=60 * 60)
    url = await _authorize_url(
        idp,
        {
            "mode": "link",
            "provider": idp.name,
            "user_id": ctx.user_id,
            # Bound to this very session: a state handed to someone else can't link
            # their provider account to this MedVault account.
            "session_hash": _session_hash(ctx.session_id),
        },
    )
    return AuthorizeResponse(authorize_url=url)


def _session_hash(session_id: str | None) -> str:
    # The state lives in Redis next to the sessions; keep only a digest of the id.
    return hashlib.sha256((session_id or "").encode()).hexdigest()


@router.get("/auth/identities", response_model=list[IdentityResponse])
async def list_identities(
    ctx: RequestContext = Depends(get_request_context),
) -> list[IdentityResponse]:
    rows = (
        await ctx.db.execute(select(UserIdentity).order_by(UserIdentity.provider))
    ).scalars().all()
    return [IdentityResponse(provider=r.provider, linked_at=r.linked_at) for r in rows]


@router.delete("/auth/identities/{provider}", status_code=status.HTTP_204_NO_CONTENT)
async def unlink_identity(
    provider: str, ctx: RequestContext = Depends(get_request_context)
) -> None:
    # RLS limits the delete to the caller's own rows.
    result = await ctx.db.execute(
        delete(UserIdentity).where(UserIdentity.provider == provider.lower())
    )
    if not result.rowcount:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not linked")
    await write_audit_log(
        ctx.db,
        actor_user_id=ctx.user_id,
        subject_patient_id=ctx.user_id,
        action="auth.identity_unlinked",
        resource_type="user_identity",
        resource_id=ctx.user_id,
        outcome="success",
        metadata={"provider": provider.lower()},
    )


# --- Callback (both flows) ----------------------------------------------------
@router.get("/auth/oauth/{provider}/callback")
async def oauth_callback(
    provider: str,
    request: Request,
    state: str = "",
    code: str | None = None,
    error: str | None = None,
    session_id: str | None = Cookie(default=None),
    client: httpx.AsyncClient = Depends(get_http_client),
):
    ip = rate_limit.client_ip(request)
    await throttle.hit(f"auth:oauth:callback:{ip}", limit=30, window_seconds=15 * 60)

    name = _known(provider)
    raw = await redis_client.getdel(_STATE_PREFIX + state) if 20 <= len(state) <= 64 else None
    if not raw:
        return _to_login(name, oauth="expired")
    saved = json.loads(raw)
    mode = saved.get("mode")
    if mode == "link":
        back = lambda r: _to_profile(r, name)  # noqa: E731
    else:
        back = lambda r: _to_login(name, oauth=r)  # noqa: E731
    if saved.get("provider") != provider.lower():
        return back("error")
    if error or not code:
        return back("cancelled")

    idp = _provider_or_404(provider)
    try:
        profile = await idp.fetch_profile(client, code, saved.get("code_verifier"))
    except oauth.OAuthError as exc:
        log.warning("external sign-in failed", extra={"provider": idp.name, "reason": str(exc)})
        return back("error")

    if mode == "link":
        return await _finish_link(idp.name, profile.subject, saved, session_id)
    return await _finish_login(idp.name, profile, ip)


async def _finish_link(provider: str, subject: str, saved: dict, session_id: str | None):
    user_id = saved.get("user_id")
    # Same browser session as the one that asked, and that session is still alive.
    if (
        not session_id
        or not secrets.compare_digest(saved.get("session_hash", ""), _session_hash(session_id))
        or not await redis_client.get(f"session:{session_id}")
    ):
        return _to_profile("error", provider)

    async with get_session_factory()() as db:
        await db.execute(
            text("SELECT set_config('app.current_user_id', :user_id, true)"),
            {"user_id": user_id},
        )
        db.add(UserIdentity(user_id=user_id, provider=provider, provider_subject=subject))
        try:
            await db.commit()
        except IntegrityError as exc:
            await db.rollback()
            taken = "user_identities_subject_unique" in str(exc.orig)
            await _audit("auth.identity_linked", "denied", user_id, provider)
            # taken: that provider account already belongs to another MedVault account.
            return _to_profile("taken" if taken else "already_linked", provider)
    await _audit("auth.identity_linked", "success", user_id, provider)
    return _to_profile("linked", provider)


def _flag(provider: str, name: str) -> bool:
    return os.getenv(f"{provider.upper()}_{name}", "false").lower() == "true"


def login_needs_email_code(provider: str) -> bool:
    """<NAME>_LOGIN_EMAIL_CODE=true asks for the emailed code after that provider."""
    return _flag(provider, "LOGIN_EMAIL_CODE")


async def _finish_login(provider: str, profile: oauth.ExternalProfile, ip: str):
    async with get_session_factory()() as db:
        row = (
            await db.execute(
                text("SELECT * FROM medvault.auth_lookup_by_identity(:provider, :subject)"),
                {"provider": provider, "subject": profile.subject},
            )
        ).first()
    if not row:
        # A new face: carry the OK account to the sign-up form.
        token = await _start_pending_signup(provider, profile)
        await _audit("auth.signup_external_started", "success", None, provider)
        return _to_signup(token, provider)
    if str(row.status) != "active":
        await _audit("auth.login", "failure", None, provider)
        return _to_login(provider, oauth="not_linked")

    try:
        # The same limits as a password sign-in, keyed by the same phone.
        await rate_limit.enforce(rate_limit.LOGIN, account=row.phone, ip=ip)
        await throttle.ensure_not_locked(row.phone)
    except HTTPException:
        await _audit("auth.login", "denied", str(row.id), provider)
        return _to_login(provider, oauth="locked")

    if login_needs_email_code(provider):
        challenge_id = await challenges.start("login", row.phone, str(row.id), row.email)
        await _audit("auth.login_external", "success", str(row.id), provider)
        return _to_login(challenge=challenge_id, sent_to=mailer.mask(row.email))

    # Imported here: the auth router imports this module for "Sign up with OK".
    from app.auth import router as auth_router

    response = RedirectResponse(f"{FRONTEND_URL}/profile", status_code=302)
    await auth_router._open_session(response, str(row.id))
    await _audit("auth.login", "success", str(row.id), provider)
    return response


# --- Sign up with OK ----------------------------------------------------------
# An OK account no MedVault account is linked to comes back from the login flow with
# a pending sign-up: a random token (in the /signup URL fragment) naming the OK id and
# what OK said about the person. The sign-up form reads it to pre-fill name and birth
# date, and sends the token with the sign-up. The OK id never leaves the server, so it
# can't be swapped for someone else's. The link is made on the brand-new account only:
# right after the sign-up (link_new_account), or, with OK_SIGNUP_EMAIL_CODE=true, once
# its emailed code is confirmed (link_after_signup).
def _valid_token(token: str) -> bool:
    return 20 <= len(token) <= 64 and token.replace("-", "").replace("_", "").isalnum()


async def _start_pending_signup(provider: str, profile: oauth.ExternalProfile) -> str:
    token = secrets.token_urlsafe(32)
    payload = {
        "provider": provider,
        "subject": profile.subject,
        "first_name": profile.first_name,
        "last_name": profile.last_name,
        "date_of_birth": profile.birth_date.isoformat() if profile.birth_date else None,
    }
    await redis_client.set(_PENDING_PREFIX + token, json.dumps(payload), ex=PENDING_SIGNUP_TTL)
    return token


@router.get("/auth/oauth/signup/{token}", response_model=PendingSignupResponse)
async def pending_signup(token: str, request: Request) -> PendingSignupResponse:
    await throttle.hit(
        f"auth:oauth:pending:{rate_limit.client_ip(request)}", limit=30, window_seconds=15 * 60
    )
    raw = await redis_client.get(_PENDING_PREFIX + token) if _valid_token(token) else None
    if not raw:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "External sign-up expired")
    data = json.loads(raw)
    return PendingSignupResponse(
        provider=data["provider"],
        first_name=data.get("first_name"),
        last_name=data.get("last_name"),
        date_of_birth=data.get("date_of_birth"),
    )


async def take_pending_signup(token: str) -> dict | None:
    """Consume a pending sign-up (single use). None when unknown or expired."""
    if not _valid_token(token):
        return None
    raw = await redis_client.getdel(_PENDING_PREFIX + token)
    return json.loads(raw) if raw else None


async def restore_pending_signup(token: str, pending: dict) -> None:
    """Put back a pending sign-up whose form was refused (phone, email or IDNP taken),
    so the person can correct it without going through OK again."""
    if _valid_token(token):
        await redis_client.set(_PENDING_PREFIX + token, json.dumps(pending), ex=PENDING_SIGNUP_TTL)


async def remember_link_after_signup(user_id: str, pending: dict) -> None:
    await redis_client.set(
        _LINK_ON_VERIFY_PREFIX + user_id,
        json.dumps({"provider": pending["provider"], "subject": pending["subject"]}),
        ex=_LINK_ON_VERIFY_TTL,
    )


def signup_needs_email_code(provider: str) -> bool:
    """Whether a sign-up started with `provider` still confirms the email with a code
    (<NAME>_SIGNUP_EMAIL_CODE). Off by default (product decision, 2026-12-10): the
    provider has proven who signs up."""
    return _flag(provider, "SIGNUP_EMAIL_CODE")


async def link_after_signup(user_id: str) -> None:
    """Called once the sign-up's emailed code is confirmed: link the OK account the
    sign-up started from (OK_SIGNUP_EMAIL_CODE=true)."""
    raw = await redis_client.getdel(_LINK_ON_VERIFY_PREFIX + user_id)
    if not raw:
        return
    pending = json.loads(raw)
    await link_new_account(user_id, pending["provider"], pending["subject"])


async def link_new_account(user_id: str, provider: str, subject: str) -> None:
    """Link a just-created account to the OK account its sign-up started from. If
    that OK account got linked elsewhere meanwhile, the new account simply stays
    unlinked (the person can link from the profile later)."""
    async with get_session_factory()() as db:
        await db.execute(
            text("SELECT set_config('app.current_user_id', :user_id, true)"),
            {"user_id": user_id},
        )
        db.add(UserIdentity(user_id=user_id, provider=provider, provider_subject=subject))
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            await _audit("auth.identity_linked", "denied", user_id, provider)
            return
    await _audit("auth.identity_linked", "success", user_id, provider)


# --- Dev-only stand-in for a provider's consent page (<NAME>_PROVIDER=mock) ------
_DEV_LABELS = {oauth.OK: "OK.ru", oauth.GOOGLE: "Google"}
_DEV_DEFAULT_IDS = {oauth.OK: "910000000001", oauth.GOOGLE: "100000000000000000001"}
_DEV_ID_PATTERNS = {oauth.OK: "[0-9]{1,32}", oauth.GOOGLE: "[A-Za-z0-9_-]{1,128}"}

_DEV_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Mock {label} sign-in</title></head>
<body>
<h1>Mock {label}</h1>
<p>Development stand-in for {label}'s consent page. Enter the {label} user id to sign in as.</p>
<form method="get" action="{action}">
  <input type="hidden" name="state" value="{state}">
  <p><label>{label} user id <input name="uid" value="{uid}" pattern="{pattern}" required></label></p>
  <p><label>First name <input name="first_name" value="Ion"></label>
     <label>Last name <input name="last_name" value="Popescu"></label>
     {birthday}</p>
  <p>{shared} {label} would share; they pre-fill a new account's sign-up form.</p>
  <button type="submit" name="decision" value="allow">Allow</button>
  <button type="submit" name="decision" value="deny" formnovalidate>Deny</button>
</form>
</body></html>"""
_DEV_BIRTHDAY = (
    '<label>Birthday <input name="birthday" value="1990-05-15" placeholder="YYYY-MM-DD"></label>'
)


def _dev_page(provider: str, state: str) -> str:
    # Google shares no birth date (it would need an extra, sensitive scope).
    with_birthday = provider == oauth.OK
    return _DEV_PAGE.format(
        label=_DEV_LABELS[provider],
        action=oauth.dev_authorize_path(provider),
        state=escape(state, quote=True),
        uid=_DEV_DEFAULT_IDS[provider],
        pattern=_DEV_ID_PATTERNS[provider],
        birthday=_DEV_BIRTHDAY if with_birthday else "",
        shared="Name and birthday are what" if with_birthday else "The names are what",
    )


@dev_router.get("/oauth/{provider}/authorize", response_class=HTMLResponse)
async def mock_authorize(
    provider: str,
    state: str = "",
    uid: str | None = None,
    decision: str | None = None,
    first_name: str = "",
    last_name: str = "",
    birthday: str = "",
):
    provider = provider.lower()
    if provider not in oauth.KNOWN_PROVIDERS or not oauth.mock_enabled(provider):
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    if decision is None:
        # The form submits to this page, which redirects through the callback to the
        # frontend; form-action covers every hop of that chain, so it lists both.
        policy = f"default-src 'none'; form-action 'self' {FRONTEND_URL}; frame-ancestors 'none'"
        return HTMLResponse(
            _dev_page(provider, state), headers={"Content-Security-Policy": policy}
        )
    query = {"state": state}
    if decision == "allow" and uid:
        query["code"] = oauth.mock_code(
            {"uid": uid, "first_name": first_name, "last_name": last_name, "birthday": birthday}
        )
    else:
        query["error"] = "access_denied"
    return RedirectResponse(f"{oauth.redirect_uri(provider)}?{urlencode(query)}", status_code=302)
