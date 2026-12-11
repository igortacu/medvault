"""Sign in with OK.ru, and linking an OK account (app/auth/oauth.py, oauth_router.py)."""
import asyncio
import hashlib
import json
import os
from contextlib import asynccontextmanager
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

from datetime import date

import httpx
from fastapi import HTTPException, Response
from sqlalchemy.exc import IntegrityError

from app.auth import demo_vault, oauth, oauth_router, sessions, throttle
from app.auth import router as auth_router
from app.auth.dependencies import RequestContext
from tests.test_auth_otp import EMAIL, PHONE, REQ, USER_ID, AuthFlowCase, run
from tests.test_institution_oauth_client import use_test_metadata_keys

OK_UID = "910000000001"


class FakeOAuthDb:
    def __init__(self, identities):
        self.identities = identities
        self.added = []
        self.commit_error = None
        self.rolled_back = False

    async def execute(self, statement, params=None):
        if "auth_lookup_by_identity" in str(statement):
            row = self.identities.get((params["provider"], params["subject"]))
            return SimpleNamespace(first=lambda: row)
        return SimpleNamespace()

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        if self.commit_error:
            raise self.commit_error

    async def rollback(self):
        self.rolled_back = True


class ExternalSigninCase(AuthFlowCase):
    def setUp(self):
        super().setUp()
        self._env = {k: os.environ.get(k) for k in (
            "OK_PROVIDER", "OAUTH_PROVIDERS", "OK_LOGIN_EMAIL_CODE", "OK_SIGNUP_EMAIL_CODE",
            "DEMO_STARTER_DOCUMENTS",
        )}
        for k in self._env:
            os.environ.pop(k, None)
        self.account = SimpleNamespace(id=USER_ID, phone=PHONE, email=EMAIL, status="active")
        self.oauth_db = FakeOAuthDb({("ok", OK_UID): self.account})
        self.oauth_audits = []
        self._orig_oauth = (
            oauth_router.redis_client, oauth_router._audit, oauth_router.get_session_factory
        )

        async def audit(action, outcome, user_id, provider):
            self.oauth_audits.append((action, outcome, provider))

        @asynccontextmanager
        async def session():
            yield self.oauth_db

        oauth_router.redis_client = self.redis
        oauth_router._audit = audit
        oauth_router.get_session_factory = lambda: session

    def tearDown(self):
        (
            oauth_router.redis_client, oauth_router._audit, oauth_router.get_session_factory
        ) = self._orig_oauth
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        super().tearDown()

    # helpers
    def start_login(self) -> str:
        resp = run(oauth_router.oauth_login("ok", REQ))
        return parse_qs(urlsplit(resp.headers["location"]).query)["state"][0]

    def callback_response(self, state, code=None, error=None, session_id=None):
        return run(oauth_router.oauth_callback(
            "ok", REQ, state=state, code=code, error=error, session_id=session_id, client=None
        ))

    def callback(self, state, code=None, error=None, session_id=None):
        resp = self.callback_response(state, code=code, error=error, session_id=session_id)
        return urlsplit(resp.headers["location"])

    def sessions_in_redis(self):
        return [k for k in self.redis.store if k.startswith("session:")]

    @staticmethod
    def fragment(location):
        return {k: v[0] for k, v in parse_qs(location.fragment).items()}


class SignatureTests(ExternalSigninCase):
    def test_signature_follows_ok_rules(self):
        params = {"method": "users.getCurrentUser", "application_key": "PUB", "format": "json"}
        secret = hashlib.md5(b"TOKEN" + b"SECRET").hexdigest()
        expected = hashlib.md5(
            ("application_key=PUBformat=jsonmethod=users.getCurrentUser" + secret).encode()
        ).hexdigest()
        self.assertEqual(oauth.ok_signature(params, "TOKEN", "SECRET"), expected)

    def test_live_provider_exchanges_code_and_reads_uid(self):
        seen = {}

        def handler(request: httpx.Request):
            if request.url.path == "/oauth/token.do":
                seen["token"] = parse_qs(request.content.decode())
                return httpx.Response(200, json={"access_token": "TOKEN", "token_type": "session"})
            seen["call"] = dict(request.url.params)
            return httpx.Response(200, json={
                "uid": OK_UID, "first_name": "Ion", "last_name": "Popescu", "birthday": "1990-05-15",
            })

        idp = oauth.OkProvider(app_id="512", public_key="PUB", secret_key="SECRET",
                               api_base="https://api.ok.test")

        async def go():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                return await idp.fetch_profile(client, "the-code")

        self.assertEqual(
            run(go()),
            oauth.ExternalProfile(OK_UID, "Ion", "Popescu", date(1990, 5, 15)),
        )
        self.assertEqual(seen["call"]["fields"], "uid,first_name,last_name,birthday")
        self.assertEqual(seen["token"]["client_secret"], ["SECRET"])
        self.assertEqual(seen["token"]["grant_type"], ["authorization_code"])
        call = seen["call"]
        sig = call.pop("sig")
        call.pop("access_token")
        self.assertEqual(sig, oauth.ok_signature(call, "TOKEN", "SECRET"))

    def test_live_provider_errors_become_oauth_errors(self):
        responses = [
            {"token.do": (400, {"error": "invalid_grant"})},
            {"token.do": (200, {"access_token": "T"}), "fb.do": (200, {"error_code": 102})},
            {"token.do": (200, {"access_token": "T"}), "fb.do": (200, {"uid": "not-a-number"})},
        ]
        idp = oauth.OkProvider(app_id="1", public_key="P", secret_key="S", api_base="https://api.ok.test")
        for table in responses:
            def handler(request, table=table):
                status, body = table[request.url.path.rsplit("/", 1)[-1]]
                return httpx.Response(status, json=body)

            async def go():
                async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                    return await idp.fetch_profile(client, "c")

            with self.assertRaises(oauth.OAuthError):
                run(go())

    def test_authorize_url_asks_only_for_the_basic_scope(self):
        idp = oauth.OkProvider(app_id="512", public_key="P", secret_key="S")
        query = parse_qs(urlsplit(idp.authorize_url("st")).query)
        self.assertEqual(query["client_id"], ["512"])
        self.assertEqual(query["scope"], ["VALUABLE_ACCESS"])
        self.assertEqual(query["state"], ["st"])
        self.assertNotIn("S", query.get("client_secret", []))


class ConfigTests(ExternalSigninCase):
    def test_mock_is_refused_in_production(self):
        os.environ["APP_ENV"] = "production"
        with self.assertRaises(RuntimeError):
            oauth.get_provider("ok")
        self.assertFalse(oauth.mock_enabled())

    def test_live_needs_its_keys(self):
        os.environ["OK_PROVIDER"] = "live"
        with self.assertRaises(RuntimeError) as ctx:
            oauth.get_provider("ok")
        self.assertIn("OK_APP_SECRET_KEY", str(ctx.exception))

    def test_providers_can_be_turned_off(self):
        os.environ["OAUTH_PROVIDERS"] = ""
        self.assertEqual(run(oauth_router.providers()).providers, [])
        with self.assertRaises(HTTPException) as ctx:
            run(oauth_router.oauth_login("ok", REQ))
        self.assertEqual(ctx.exception.status_code, 404)

    def test_unknown_provider_is_404(self):
        with self.assertRaises(HTTPException):
            run(oauth_router.oauth_login("facebook", REQ))


class LoginTests(ExternalSigninCase):
    def test_linked_account_is_signed_in_without_an_emailed_code(self):
        state = self.start_login()
        stored = json.loads(self.redis.store[f"auth_oauth:{state}"])
        self.assertEqual(stored, {"mode": "login", "provider": "ok"})
        self.assertEqual(self.redis.ttls[f"auth_oauth:{state}"], oauth_router.OAUTH_STATE_TTL)

        response = self.callback_response(state, code=f"mock.{OK_UID}")
        self.assertEqual(urlsplit(response.headers["location"]).path, "/profile")
        cookie = response.headers["set-cookie"]
        self.assertIn("session_id=", cookie)
        self.assertIn("HttpOnly", cookie)
        self.assertIn("samesite=lax", cookie.lower())
        self.assertEqual(self.outbox(), [])
        [key] = self.sessions_in_redis()
        self.assertEqual(json.loads(self.redis.store[key])["user_id"], USER_ID)
        self.assertIn(("auth.login", "success", "ok"), self.oauth_audits)

    def test_email_code_after_ok_can_be_turned_back_on(self):
        os.environ["OK_LOGIN_EMAIL_CODE"] = "true"
        location = self.callback(self.start_login(), code=f"mock.{OK_UID}")
        self.assertEqual(location.path, "/login")
        frag = self.fragment(location)
        self.assertEqual(frag["sent_to"], "m***@e***.com")
        self.assertEqual(len(self.outbox()), 1)
        self.assertFalse(self.sessions_in_redis())
        self.assertIn(("auth.login_external", "success", "ok"), self.oauth_audits)

        # The usual second step finishes it.
        response = Response()
        run(auth_router.login_verify(
            auth_router.CodeRequest(challenge_id=frag["challenge"], code=self.last_code()),
            response, REQ,
        ))
        self.assertIn("session_id=", response.headers["set-cookie"])

    def test_state_is_single_use(self):
        state = self.start_login()
        self.callback(state, code=f"mock.{OK_UID}")
        again = self.callback(state, code=f"mock.{OK_UID}")
        self.assertEqual(self.fragment(again), {"oauth": "expired", "provider": "ok"})
        self.assertEqual(len(self.sessions_in_redis()), 1)

    def test_unknown_or_forged_state(self):
        for state in ("", "x" * 43, "short"):
            self.assertEqual(
                self.fragment(self.callback(state, code="mock.1")),
                {"oauth": "expired", "provider": "ok"},
            )

    def test_unlinked_ok_account_goes_to_a_prefilled_sign_up(self):
        code = oauth.mock_code(
            {"uid": "555", "first_name": "Ion", "last_name": "Popescu", "birthday": "1990-05-15"}
        )
        location = self.callback(self.start_login(), code=code)
        self.assertEqual(location.path, "/signup")
        token = self.fragment(location)["oauth_signup"]
        self.assertEqual(self.outbox(), [])
        self.assertFalse(self.sessions_in_redis())
        self.assertNotIn("555", location.geturl())

        prefill = run(oauth_router.pending_signup(token, REQ))
        self.assertEqual(
            (prefill.first_name, prefill.last_name, prefill.date_of_birth),
            ("Ion", "Popescu", date(1990, 5, 15)),
        )
        # Reading it doesn't consume it; the sign-up does.
        self.assertIsNotNone(run(oauth_router.take_pending_signup(token)))
        self.assertIsNone(run(oauth_router.take_pending_signup(token)))
        with self.assertRaises(HTTPException):
            run(oauth_router.pending_signup(token, REQ))

    def test_inactive_account_answers_like_an_unlinked_one(self):
        self.account.status = "pending_verification"
        location = self.callback(self.start_login(), code=f"mock.{OK_UID}")
        self.assertEqual(self.fragment(location), {"oauth": "not_linked", "provider": "ok"})
        self.assertFalse(self.sessions_in_redis())

    def test_denied_at_ok(self):
        location = self.callback(self.start_login(), error="access_denied")
        self.assertEqual(self.fragment(location), {"oauth": "cancelled", "provider": "ok"})

    def test_bad_code_is_an_error(self):
        location = self.callback(self.start_login(), code="forged")
        self.assertEqual(self.fragment(location), {"oauth": "error", "provider": "ok"})

    def test_locked_phone_gets_no_session(self):
        self.redis.store[f"auth:fail:{PHONE}"] = str(throttle.LOGIN_MAX_FAILURES + 1)
        location = self.callback(self.start_login(), code=f"mock.{OK_UID}")
        self.assertEqual(self.fragment(location), {"oauth": "locked", "provider": "ok"})
        self.assertEqual(self.outbox(), [])
        self.assertFalse(self.sessions_in_redis())


class LinkTests(ExternalSigninCase):
    def start_link(self):
        sid = run(sessions.create(USER_ID))
        ctx = RequestContext(user_id=USER_ID, db=None, session_id=sid)
        resp = run(oauth_router.link_identity("ok", REQ, ctx))
        state = parse_qs(urlsplit(resp.authorize_url).query)["state"][0]
        return sid, state

    def test_link_from_the_same_session(self):
        sid, state = self.start_link()
        self.assertNotIn(sid, self.redis.store[f"auth_oauth:{state}"])
        location = self.callback(state, code="mock.777", session_id=sid)
        self.assertEqual((location.path, location.query), ("/profile", "oauth=linked&provider=ok"))
        [identity] = self.oauth_db.added
        self.assertEqual(
            (str(identity.user_id), identity.provider, identity.provider_subject),
            (USER_ID, "ok", "777"),
        )
        self.assertIn(("auth.identity_linked", "success", "ok"), self.oauth_audits)

    def test_link_refused_from_another_session(self):
        _, state = self.start_link()
        other = run(sessions.create(USER_ID))
        for session_id in (None, other):
            sid, state = self.start_link()
            location = self.callback(state, code="mock.777", session_id=session_id)
            self.assertEqual(location.query, "oauth=error&provider=ok")
        self.assertEqual(self.oauth_db.added, [])

    def test_link_refused_after_sign_out(self):
        sid, state = self.start_link()
        run(sessions.destroy(sid, USER_ID))
        location = self.callback(state, code="mock.777", session_id=sid)
        self.assertEqual(location.query, "oauth=error&provider=ok")

    def test_ok_account_already_used_by_someone_else(self):
        sid, state = self.start_link()
        self.oauth_db.commit_error = IntegrityError(
            "INSERT", {}, Exception('violates unique constraint "user_identities_subject_unique"')
        )
        location = self.callback(state, code="mock.777", session_id=sid)
        self.assertEqual(location.query, "oauth=taken&provider=ok")
        self.assertTrue(self.oauth_db.rolled_back)

    def test_link_state_cannot_finish_a_login(self):
        sid, state = self.start_link()
        location = self.callback(state, code=f"mock.{OK_UID}", session_id=None)
        self.assertEqual(location.path, "/profile")
        self.assertEqual(self.outbox(), [])


class DevPageTests(ExternalSigninCase):
    def test_mock_consent_page_and_decisions(self):
        page = run(oauth_router.mock_authorize("ok", state='"><script>'))
        self.assertNotIn('"><script>', page.body.decode())
        allow = run(oauth_router.mock_authorize(
            "ok", state="s", uid="42", decision="allow", first_name="Ana", last_name="Lupu", birthday="bad",
        ))
        query = parse_qs(urlsplit(allow.headers["location"]).query)
        self.assertEqual(query["state"], ["s"])
        profile = run(oauth.MockOkProvider().fetch_profile(None, query["code"][0]))
        self.assertEqual(profile, oauth.ExternalProfile("42", "Ana", "Lupu", None))
        deny = run(oauth_router.mock_authorize("ok", state="s", uid="42", decision="deny"))
        self.assertIn("error=access_denied", deny.headers["location"])

    def test_mock_consent_page_hidden_in_live_mode(self):
        os.environ["OK_PROVIDER"] = "live"
        with self.assertRaises(HTTPException):
            run(oauth_router.mock_authorize("ok", state="s"))


class SignupWithOkCase(ExternalSigninCase):
    BODY = dict(
        first_name="Ion", last_name="Popescu", phone="069000000", email=EMAIL,
        date_of_birth=date(1990, 5, 15), password="Str0ng!Passw", idnp="2001 2345 67891",
    )

    def setUp(self):
        super().setUp()
        use_test_metadata_keys()
        self.response = Response()

    def pending_token(self, uid="555"):
        location = self.callback(self.start_login(), code=f"mock.{uid}")
        return self.fragment(location)["oauth_signup"]

    def signup(self, **over):
        async def go():
            self.response = Response()
            resp = await auth_router.signup(
                auth_router.SignupRequest(**{**self.BODY, **over}), REQ, self.response
            )
            await asyncio.gather(*list(auth_router._background))
            return resp

        return run(go())

    def ran(self, function):
        return any(function in statement for statement, _ in self.db.statements)


class SignupWithOkTests(SignupWithOkCase):
    """Default: a sign-up started with OK signs in at once, no emailed code."""

    def test_new_account_is_signed_in_and_linked_without_a_code(self):
        token = self.pending_token()
        resp = self.signup(external_signup=token)
        self.assertIsInstance(resp, auth_router.CurrentUser)
        self.assertEqual(str(resp.id), USER_ID)
        cookie = self.response.headers["set-cookie"]
        self.assertIn("session_id=", cookie)
        self.assertIn("HttpOnly", cookie)
        self.assertEqual(self.outbox(), [])
        # Activated as proven by OK, not by email.
        self.assertTrue(self.ran("auth_activate_external_user"))
        self.assertFalse(self.ran("auth_activate_user("))
        [identity] = self.oauth_db.added
        self.assertEqual(
            (str(identity.user_id), identity.provider, identity.provider_subject),
            (USER_ID, "ok", "555"),
        )
        self.assertIn(("auth.identity_linked", "success", "ok"), self.oauth_audits)
        # Single use.
        with self.assertRaises(HTTPException) as ctx:
            self.signup(external_signup=token)
        self.assertEqual(ctx.exception.detail, {"errors": {"external_signup": "expired"}})

    def test_taken_phone_email_or_idnp_is_a_conflict_and_keeps_the_token(self):
        token = self.pending_token()
        self.db.scalar = None  # auth_register_user -> NULL: an active account owns one
        with self.assertRaises(HTTPException) as ctx:
            self.signup(external_signup=token)
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertNotIn("set-cookie", self.response.headers)
        self.assertEqual(self.oauth_db.added, [])
        self.assertFalse(self.sessions_in_redis())
        # Corrected form, same OK hand-off.
        self.db.scalar = USER_ID
        self.assertIsInstance(self.signup(external_signup=token), auth_router.CurrentUser)

    def test_ok_account_linked_elsewhere_meanwhile_still_signs_in(self):
        token = self.pending_token()
        self.oauth_db.commit_error = IntegrityError(
            "INSERT", {}, Exception('violates unique constraint "user_identities_subject_unique"')
        )
        self.signup(external_signup=token)
        self.assertIn("session_id=", self.response.headers["set-cookie"])
        self.assertIn(("auth.identity_linked", "denied", "ok"), self.oauth_audits)

    def test_plain_sign_up_still_gets_a_code(self):
        resp = self.signup()
        self.assertIsInstance(resp, auth_router.ChallengeResponse)
        self.assertNotIn("set-cookie", self.response.headers)
        self.assertEqual(len(self.outbox()), 1)

    def test_starter_documents_only_when_turned_on(self):
        calls = []

        async def fake_fill(*args):
            calls.append(args)
            return 11

        original = demo_vault._fill
        demo_vault._fill = fake_fill
        try:
            self.signup(external_signup=self.pending_token())
            self.assertEqual(calls, [])
            os.environ["DEMO_STARTER_DOCUMENTS"] = "true"
            self.signup(external_signup=self.pending_token(uid="556"))
            self.assertEqual(calls, [(USER_ID, "Ion", "Popescu", date(1990, 5, 15))])
        finally:
            demo_vault._fill = original

    def test_starter_documents_never_in_production(self):
        os.environ["DEMO_STARTER_DOCUMENTS"] = "true"
        original = os.environ.get("APP_ENV")
        os.environ["APP_ENV"] = "production"
        try:
            self.assertFalse(demo_vault.enabled())
        finally:
            if original is None:
                os.environ.pop("APP_ENV", None)
            else:
                os.environ["APP_ENV"] = original

    def test_a_failing_starter_vault_never_fails_the_sign_up(self):
        async def broken(*args):
            raise RuntimeError("minio down")

        os.environ["DEMO_STARTER_DOCUMENTS"] = "true"
        original = demo_vault._fill
        demo_vault._fill = broken
        try:
            with self.assertLogs("medvault.demo", "ERROR"):
                resp = self.signup(external_signup=self.pending_token())
        finally:
            demo_vault._fill = original
        self.assertIsInstance(resp, auth_router.CurrentUser)


class SignupWithOkEmailCodeTests(SignupWithOkCase):
    """OK_SIGNUP_EMAIL_CODE=true: the sign-up started with OK confirms the email first."""

    def setUp(self):
        super().setUp()
        os.environ["OK_SIGNUP_EMAIL_CODE"] = "true"

    def verify(self, challenge_id):
        response = Response()
        run(auth_router.signup_verify(
            auth_router.CodeRequest(challenge_id=challenge_id, code=self.last_code()), response, REQ
        ))
        return response

    def test_new_account_is_linked_once_the_email_code_is_confirmed(self):
        token = self.pending_token()
        resp = self.signup(external_signup=token)
        # Nothing linked before the email is proven.
        self.assertEqual(self.oauth_db.added, [])
        response = self.verify(resp.challenge_id)
        self.assertIn("session_id=", response.headers["set-cookie"])
        [identity] = self.oauth_db.added
        self.assertEqual(
            (str(identity.user_id), identity.provider, identity.provider_subject),
            (USER_ID, "ok", "555"),
        )
        self.assertIn(("auth.identity_linked", "success", "ok"), self.oauth_audits)
        # The token was single use.
        with self.assertRaises(HTTPException) as ctx:
            self.signup(external_signup=token)
        self.assertEqual(ctx.exception.status_code, 422)
        self.assertEqual(ctx.exception.detail, {"errors": {"external_signup": "expired"}})

    def test_invalid_form_keeps_the_token(self):
        token = self.pending_token()
        with self.assertRaises(HTTPException):
            self.signup(external_signup=token, idnp="123")
        self.assertIsNotNone(run(oauth_router.pending_signup(token, REQ)))

    def test_taken_identity_links_nothing(self):
        token = self.pending_token()
        self.db.scalar = None  # phone or email belongs to an active account: decoy
        self.signup(external_signup=token)
        self.assertFalse([k for k in self.redis.store if k.startswith("auth_oauth_link_on_verify:")])
        self.assertEqual(self.oauth_db.added, [])

    def test_plain_sign_up_links_nothing(self):
        resp = self.signup()
        self.verify(resp.challenge_id)
        self.assertEqual(self.oauth_db.added, [])

    def test_ok_account_linked_elsewhere_meanwhile_still_activates(self):
        token = self.pending_token()
        resp = self.signup(external_signup=token)
        self.oauth_db.commit_error = IntegrityError(
            "INSERT", {}, Exception('violates unique constraint "user_identities_subject_unique"')
        )
        response = self.verify(resp.challenge_id)
        self.assertIn("session_id=", response.headers["set-cookie"])
        self.assertIn(("auth.identity_linked", "denied", "ok"), self.oauth_audits)

    def test_unknown_token_is_404_and_bad_shapes_never_reach_redis(self):
        for token in ("x" * 43, "short", "../../etc"):
            with self.assertRaises(HTTPException):
                run(oauth_router.pending_signup(token, REQ))
