"""Sign in with Google (app/auth/oauth.py GoogleProvider), through the same flows as OK."""
import base64
import hashlib
import json
import os
import time
from urllib.parse import parse_qs, urlsplit

import httpx
from fastapi import HTTPException

from app.auth import oauth, oauth_router, sessions
from app.auth.dependencies import RequestContext
from tests.test_auth_otp import REQ, USER_ID, run
from tests.test_external_signin import ExternalSigninCase, SignupWithOkCase

GOOGLE_SUB = "109876543210987654321"
CLIENT_ID = "123-abc.apps.googleusercontent.com"
_GOOGLE_ENV = (
    "GOOGLE_PROVIDER", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REDIRECT_URI",
    "GOOGLE_LOGIN_EMAIL_CODE", "GOOGLE_SIGNUP_EMAIL_CODE",
)


def id_token(**over) -> str:
    now = int(time.time())
    claims = {
        "iss": "https://accounts.google.com", "aud": CLIENT_ID, "azp": CLIENT_ID,
        "sub": GOOGLE_SUB, "given_name": "Ana", "family_name": "Lupu",
        "iat": now, "exp": now + 3600,
        **over,
    }
    claims = {k: v for k, v in claims.items() if v is not None}

    def part(value):
        return base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")

    return f"{part({'alg': 'RS256', 'kid': 'k'})}.{part(claims)}.c2ln"


def s256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


class GoogleCase(ExternalSigninCase):
    def setUp(self):
        super().setUp()
        self._google_env = {k: os.environ.get(k) for k in _GOOGLE_ENV}
        for k in _GOOGLE_ENV:
            os.environ.pop(k, None)
        os.environ["OAUTH_PROVIDERS"] = "ok,google"
        self.oauth_db.identities[("google", GOOGLE_SUB)] = self.account

    def tearDown(self):
        for k, v in self._google_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        super().tearDown()

    def start_google_login(self):
        resp = run(oauth_router.oauth_login("google", REQ))
        url = urlsplit(resp.headers["location"])
        return url, parse_qs(url.query)["state"][0]

    def google_callback(self, state, code=None, error=None, session_id=None, client=None):
        resp = run(oauth_router.oauth_callback(
            "google", REQ, state=state, code=code, error=error, session_id=session_id,
            client=client,
        ))
        return resp, urlsplit(resp.headers["location"])


class GoogleProviderTests(GoogleCase):
    def provider(self):
        return oauth.GoogleProvider(client_id=CLIENT_ID, client_secret="SECRET")

    def fetch(self, handler, verifier="the-verifier"):
        async def go():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                return await self.provider().fetch_profile(client, "the-code", verifier)

        return run(go())

    def test_authorize_url_uses_pkce_and_asks_for_no_email(self):
        query = parse_qs(urlsplit(self.provider().authorize_url("st", "CHAL")).query)
        self.assertEqual(query["client_id"], [CLIENT_ID])
        self.assertEqual(query["scope"], ["openid profile"])
        self.assertEqual(query["state"], ["st"])
        self.assertEqual(query["code_challenge"], ["CHAL"])
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(
            query["redirect_uri"], ["http://localhost:8000/api/v1/auth/oauth/google/callback"]
        )
        self.assertNotIn("client_secret", query)
        with self.assertRaises(oauth.OAuthError):
            self.provider().authorize_url("st")

    def test_exchanges_code_with_verifier_and_reads_the_id_token(self):
        seen = {}

        def handler(request: httpx.Request):
            seen["url"] = str(request.url)
            seen["form"] = parse_qs(request.content.decode())
            return httpx.Response(200, json={"access_token": "AT", "id_token": id_token()})

        profile = self.fetch(handler)
        self.assertEqual(profile, oauth.ExternalProfile(GOOGLE_SUB, "Ana", "Lupu", None))
        self.assertEqual(seen["url"], "https://oauth2.googleapis.com/token")
        self.assertEqual(seen["form"]["code_verifier"], ["the-verifier"])
        self.assertEqual(seen["form"]["client_secret"], ["SECRET"])
        self.assertEqual(seen["form"]["grant_type"], ["authorization_code"])

    def test_unusable_answers_become_oauth_errors(self):
        bad = [
            (400, {"error": "invalid_grant"}),
            (200, {"access_token": "AT"}),
            (200, {"id_token": "not-a-jwt"}),
            (200, {"id_token": id_token(iss="https://evil.example")}),
            (200, {"id_token": id_token(aud="someone-else")}),
            (200, {"id_token": id_token(azp="someone-else")}),
            (200, {"id_token": id_token(exp=int(time.time()) - 3600)}),
            (200, {"id_token": id_token(exp=None)}),
            (200, {"id_token": id_token(iat=int(time.time()) + 3600)}),
            (200, {"id_token": id_token(sub=None)}),
            (200, {"id_token": id_token(sub="has spaces")}),
        ]
        for status, body in bad:
            with self.subTest(body=body), self.assertRaises(oauth.OAuthError):
                self.fetch(lambda request, s=status, b=body: httpx.Response(s, json=b))

    def test_no_verifier_no_exchange(self):
        def handler(request):
            raise AssertionError("must not call Google")

        with self.assertRaises(oauth.OAuthError):
            self.fetch(handler, verifier=None)

    def test_live_needs_its_keys(self):
        os.environ["GOOGLE_PROVIDER"] = "live"
        with self.assertRaises(RuntimeError) as ctx:
            oauth.get_provider("google")
        self.assertIn("GOOGLE_CLIENT_SECRET", str(ctx.exception))

    def test_mock_is_refused_in_production(self):
        os.environ["APP_ENV"] = "production"
        with self.assertRaises(RuntimeError) as ctx:
            oauth.get_provider("google")
        self.assertIn("GOOGLE_PROVIDER", str(ctx.exception))
        self.assertFalse(oauth.mock_enabled("google"))


class ProviderListTests(GoogleCase):
    def test_order_follows_the_setting_and_unknown_names_are_ignored(self):
        os.environ["OAUTH_PROVIDERS"] = " Google, facebook, ok, google "
        self.assertEqual(run(oauth_router.providers()).providers, ["google", "ok"])

    def test_ok_alone_hides_google(self):
        os.environ["OAUTH_PROVIDERS"] = "ok"
        with self.assertRaises(HTTPException) as ctx:
            run(oauth_router.oauth_login("google", REQ))
        self.assertEqual(ctx.exception.status_code, 404)

    def test_each_provider_has_its_own_mode(self):
        os.environ["OK_PROVIDER"] = "live"
        self.assertIsInstance(oauth.get_provider("google"), oauth.MockProvider)
        self.assertTrue(oauth.mock_enabled())
        self.assertFalse(oauth.mock_enabled("ok"))
        self.assertTrue(oauth.mock_enabled("google"))


class GoogleLoginTests(GoogleCase):
    def test_state_keeps_the_pkce_verifier_and_only_its_hash_leaves(self):
        os.environ.update(
            GOOGLE_PROVIDER="live", GOOGLE_CLIENT_ID=CLIENT_ID, GOOGLE_CLIENT_SECRET="SECRET"
        )
        url, state = self.start_google_login()
        self.assertEqual(url.netloc, "accounts.google.com")
        stored = json.loads(self.redis.store[f"auth_oauth:{state}"])
        verifier = stored.pop("code_verifier")
        self.assertEqual(stored, {"mode": "login", "provider": "google"})
        self.assertTrue(43 <= len(verifier) <= 128)
        query = parse_qs(url.query)
        self.assertEqual(query["code_challenge"], [s256(verifier)])
        self.assertNotIn(verifier, url.geturl())

        seen = {}

        def handler(request: httpx.Request):
            seen["form"] = parse_qs(request.content.decode())
            return httpx.Response(200, json={"id_token": id_token()})

        async def go():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                return await oauth_router.oauth_callback(
                    "google", REQ, state=state, code="real-code", session_id=None, client=client
                )

        response = run(go())
        self.assertEqual(seen["form"]["code_verifier"], [verifier])
        self.assertEqual(urlsplit(response.headers["location"]).path, "/profile")
        self.assertIn("session_id=", response.headers["set-cookie"])

    def test_linked_google_account_signs_in(self):
        url, state = self.start_google_login()
        self.assertEqual(url.path, "/api/v1/dev/oauth/google/authorize")
        response, location = self.google_callback(state, code=f"mock.{GOOGLE_SUB}")
        self.assertEqual(location.path, "/profile")
        self.assertIn("session_id=", response.headers["set-cookie"])
        self.assertEqual(self.outbox(), [])
        self.assertIn(("auth.login", "success", "google"), self.oauth_audits)

    def test_google_email_code_is_its_own_switch(self):
        os.environ["OK_LOGIN_EMAIL_CODE"] = "true"
        _, location = self.google_callback(self.start_google_login()[1], code=f"mock.{GOOGLE_SUB}")
        self.assertEqual(location.path, "/profile")
        os.environ["GOOGLE_LOGIN_EMAIL_CODE"] = "true"
        _, location = self.google_callback(self.start_google_login()[1], code=f"mock.{GOOGLE_SUB}")
        self.assertEqual(location.path, "/login")
        self.assertIn("challenge", self.fragment(location))

    def test_an_ok_state_cannot_finish_at_the_google_callback(self):
        _, location = self.google_callback(self.start_login(), code=f"mock.{GOOGLE_SUB}")
        self.assertEqual(self.fragment(location), {"oauth": "error", "provider": "google"})
        self.assertFalse(self.sessions_in_redis())

    def test_results_name_google(self):
        _, location = self.google_callback(self.start_google_login()[1], error="access_denied")
        self.assertEqual(self.fragment(location), {"oauth": "cancelled", "provider": "google"})
        _, location = self.google_callback("x" * 43, code="mock.1")
        self.assertEqual(self.fragment(location), {"oauth": "expired", "provider": "google"})

    def test_unknown_provider_in_the_path_is_not_echoed(self):
        resp = run(oauth_router.oauth_callback(
            "evil<script>", REQ, state="x" * 43, code="c", session_id=None, client=None
        ))
        self.assertEqual(self.fragment(urlsplit(resp.headers["location"])), {"oauth": "expired"})

    def test_unlinked_google_account_goes_to_a_prefilled_sign_up(self):
        code = oauth.mock_code({"uid": "200000000000000000002", "first_name": "Ana",
                                "last_name": "Lupu"})
        _, location = self.google_callback(self.start_google_login()[1], code=code)
        self.assertEqual(location.path, "/signup")
        self.assertEqual(self.fragment(location)["provider"], "google")
        prefill = run(oauth_router.pending_signup(self.fragment(location)["oauth_signup"], REQ))
        self.assertEqual(
            (prefill.provider, prefill.first_name, prefill.last_name, prefill.date_of_birth),
            ("google", "Ana", "Lupu", None),
        )


class GoogleLinkTests(GoogleCase):
    def test_link_google_next_to_ok(self):
        sid = run(sessions.create(USER_ID))
        ctx = RequestContext(user_id=USER_ID, db=None, session_id=sid)
        resp = run(oauth_router.link_identity("google", REQ, ctx))
        state = parse_qs(urlsplit(resp.authorize_url).query)["state"][0]
        self.assertIn("code_verifier", json.loads(self.redis.store[f"auth_oauth:{state}"]))
        _, location = self.google_callback(state, code="mock.300", session_id=sid)
        self.assertEqual(location.query, "oauth=linked&provider=google")
        [identity] = self.oauth_db.added
        self.assertEqual((identity.provider, identity.provider_subject), ("google", "300"))


class GoogleDevPageTests(GoogleCase):
    def test_google_mock_page_has_no_birthday_and_returns_to_google(self):
        page = run(oauth_router.mock_authorize("google", state="s")).body.decode()
        self.assertIn("Mock Google", page)
        self.assertNotIn('name="birthday"', page)
        allow = run(oauth_router.mock_authorize(
            "google", state="s", uid=GOOGLE_SUB, decision="allow", first_name="Ana",
        ))
        location = urlsplit(allow.headers["location"])
        self.assertEqual(location.path, "/api/v1/auth/oauth/google/callback")

    def test_unknown_or_disabled_provider_has_no_page(self):
        with self.assertRaises(HTTPException):
            run(oauth_router.mock_authorize("facebook", state="s"))
        os.environ["GOOGLE_PROVIDER"] = "live"
        with self.assertRaises(HTTPException):
            run(oauth_router.mock_authorize("google", state="s"))


class SignupWithGoogleTests(SignupWithOkCase, GoogleCase):
    def google_token(self, sub="200000000000000000002"):
        _, location = self.google_callback(self.start_google_login()[1], code=f"mock.{sub}")
        return self.fragment(location)["oauth_signup"]

    def test_new_account_is_linked_to_google(self):
        self.signup(external_signup=self.google_token())
        self.assertIn("session_id=", self.response.headers["set-cookie"])
        [identity] = self.oauth_db.added
        self.assertEqual(
            (identity.provider, identity.provider_subject), ("google", "200000000000000000002")
        )

    def test_google_sign_up_code_is_its_own_switch(self):
        os.environ["OK_SIGNUP_EMAIL_CODE"] = "true"
        self.signup(external_signup=self.google_token())
        self.assertIn("session_id=", self.response.headers["set-cookie"])
        os.environ["GOOGLE_SIGNUP_EMAIL_CODE"] = "true"
        self.signup(external_signup=self.google_token(sub="300"))
        self.assertNotIn("set-cookie", self.response.headers)
        self.assertEqual(len(self.outbox()), 1)


# Keep unittest from running the imported base cases a second time here.
del ExternalSigninCase, SignupWithOkCase
