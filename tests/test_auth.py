import json
import os
import re
import uuid
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from itsdangerous import URLSafeTimedSerializer
from app import app, db
from flask import session
from models import SupabaseAuthSession, User


class SupabaseAuthTestCase(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        app.config["AUTH_TEST_LOCAL_LOGIN"] = False
        self.client = app.test_client()
        self.email = f"auth-{uuid.uuid4().hex}@rrce.edu"
        self.supabase_user_id = str(uuid.uuid4())

    def tearDown(self):
        with app.app_context():
            User.query.filter_by(email=self.email).delete()
            SupabaseAuthSession.query.filter_by(
                supabase_user_id=self.supabase_user_id
            ).delete()
            db.session.commit()
        app.config.pop("AUTH_TEST_LOCAL_LOGIN", None)

    def make_auth_response(self, email=None, confirmed=True):
        user = SimpleNamespace(
            id=self.supabase_user_id,
            email=email or self.email,
            email_confirmed_at="2026-01-01T00:00:00Z" if confirmed else None,
            confirmed_at=None,
            user_metadata={"full_name": "New Student"},
        )
        return SimpleNamespace(
            user=user,
            session=SimpleNamespace(
                access_token="test-token",
                refresh_token="test-refresh-token",
                expires_at=4102444800,
            ),
        )

    def test_signin_and_signup_views_have_distinct_fields_and_google_actions(self):
        signin = self.client.get("/login")
        signup = self.client.get("/signup")

        self.assertEqual(signin.status_code, 200)
        self.assertEqual(signin.data.count(b'name="password"'), 1)
        self.assertNotIn(b'name="confirm_password"', signin.data)
        self.assertIn(b"Continue with Google", signin.data)
        self.assertIn(b'rel="manifest"', signin.data)
        self.assertIn(
            b'name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0"',
            signin.data,
        )
        self.assertIn(b'name="apple-mobile-web-app-capable" content="yes"', signin.data)
        self.assertIn(b'name="theme-color" content="#6344f5"', signin.data)
        self.assertEqual(signup.status_code, 200)
        self.assertEqual(signup.data.count(b'name="password"'), 1)
        self.assertIn(b'name="confirm_password"', signup.data)
        self.assertIn(b"At least 1 uppercase letter", signup.data)
        self.assertIn(b"Continue with Google", signup.data)
        self.assertEqual(signup.data.count(b"password-visibility-toggle"), 2)

    def test_authenticated_login_redirect_uses_only_the_flask_session(self):
        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = self.supabase_user_id
            browser_session["email"] = self.email
            browser_session["logged_in"] = True

        with patch("app.get_current_user", side_effect=AssertionError):
            response = self.client.get("/login")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/dashboard")

    def test_public_template_context_does_not_resolve_a_user_record(self):
        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = self.supabase_user_id
            browser_session["email"] = self.email
            browser_session["logged_in"] = True

        with patch("app.get_current_user", side_effect=AssertionError), \
                patch("app.contributor_data", return_value=([], None)):
            response = self.client.get("/")

        self.assertEqual(response.status_code, 200)

    def test_pwa_manifest_has_notevault_install_metadata(self):
        response = self.client.get("/static/manifest.json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers["Cache-Control"],
            "public, max-age=3600",
        )
        manifest = json.loads(response.data)
        self.assertEqual(manifest["name"], "NoteVault")
        self.assertEqual(manifest["short_name"], "NoteVault")
        self.assertEqual(manifest["start_url"], "/")
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual(manifest["background_color"], "#ffffff")
        self.assertEqual(manifest["theme_color"], "#6344f5")
        self.assertEqual(manifest["icons"][0]["src"], "/static/favicon.svg")

    def test_signup_checks_password_server_side_and_sends_confirmation_redirect(self):
        with patch("app.sign_up_with_password") as signup:
            invalid = self.client.post(
                "/signup",
                data={
                    "email": self.email,
                    "password": "lowercase1!",
                    "confirm_password": "lowercase1!",
                },
            )
            self.assertEqual(invalid.status_code, 200)
            self.assertIn(b"uppercase letter", invalid.data)
            signup.assert_not_called()

            mismatch = self.client.post(
                "/signup",
                data={
                    "email": self.email,
                    "password": "ValidPass1!",
                    "confirm_password": "ValidPass2!",
                },
            )
            self.assertIn(b"password fields do not match", mismatch.data)
            signup.assert_not_called()

            valid = self.client.post(
                "/signup",
                data={
                    "email": self.email,
                    "password": "ValidPass1!",
                    "confirm_password": "ValidPass1!",
                },
                follow_redirects=True,
            )
        self.assertEqual(valid.status_code, 200)
        self.assertIn(b"confirm your email address", valid.data)
        signup.assert_called_once()
        self.assertEqual(signup.call_args.args[:2], (self.email, "ValidPass1!"))
        self.assertTrue(signup.call_args.args[2].endswith("/auth/callback"))

    def test_google_login_uses_supabase_provider_redirect(self):
        def start_oauth(*args, **kwargs):
            session["pkce_code_verifier"] = "generated-verifier"
            return SimpleNamespace(url="https://accounts.google.test/authorize")

        with patch(
            "app.start_google_oauth",
            side_effect=start_oauth,
        ) as start_oauth:
            response = self.client.get("/auth/google")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"],
            "https://accounts.google.test/authorize",
        )
        self.assertTrue(start_oauth.call_args.args[0].endswith("/auth/callback"))
        self.assertEqual(
            start_oauth.call_args.kwargs["query_params"],
            {"prompt": "select_account"},
        )
        pkce_cookie = next(
            value
            for value in response.headers.getlist("Set-Cookie")
            if value.startswith("nv_pkce=")
        )
        self.assertIn("HttpOnly", pkce_cookie)
        self.assertIn("SameSite=Lax", pkce_cookie)
        self.assertIn("Path=/", pkce_cookie)
        self.assertIn("Max-Age=600", pkce_cookie)
        with self.client.session_transaction() as browser_session:
            self.assertNotIn("pkce_code_verifier", browser_session)
            self.assertTrue(browser_session["google_oauth_pending"])

    def test_missing_user_id_profile_requires_onboarding(self):
        from services.auth_service import _find_profile

        query = Mock()
        query.select.return_value = query
        query.eq.return_value = query
        query.limit.return_value = query
        query.execute.return_value = SimpleNamespace(data=[])
        client = Mock()
        client.table.return_value = query

        profile = _find_profile(client, self.supabase_user_id)

        self.assertIsNone(profile)
        client.table.assert_called_once_with("user_profiles")
        query.eq.assert_called_once_with("user_id", self.supabase_user_id)
        query.execute.assert_called_once_with()

    def test_auth_service_profile_lookup_falls_back_to_email(self):
        from services.auth_service import get_user_profile

        profile = {"email": self.email, "branch": "CSE", "semester": 3}
        filters = {}
        query = Mock()
        query.select.return_value = query
        query.eq.side_effect = lambda field, value: (
            filters.update({field: value}) or query
        )
        query.limit.return_value = query
        query.execute.side_effect = lambda: SimpleNamespace(
            data=[profile] if filters.get("email") == self.email else []
        )
        client = Mock()
        client.table.return_value = query

        with patch("services.auth_service._profile_admin_client", return_value=client):
            result = get_user_profile(self.supabase_user_id, None, self.email)

        self.assertIs(result, profile)
        self.assertEqual(
            [call.args for call in query.eq.call_args_list],
            [
                ("user_id", self.supabase_user_id),
                ("email", self.email),
            ],
        )

    def test_auth_service_forces_google_account_chooser(self):
        oauth_method = Mock(
            return_value=SimpleNamespace(url="https://accounts.google.test")
        )
        auth_client = SimpleNamespace(
            auth=SimpleNamespace(sign_in_with_oauth=oauth_method)
        )
        with patch("services.auth_service._auth_client", return_value=auth_client):
            from services.auth_service import start_google_oauth

            start_google_oauth("https://notevault.test/auth/callback")

        oauth_method.assert_called_once_with({
            "provider": "google",
            "options": {
                "redirect_to": "https://notevault.test/auth/callback",
                "query_params": {"prompt": "select_account"},
            },
        })

    def test_auth_service_reuses_its_supabase_client(self):
        from services.auth_service import _auth_client

        client = Mock()
        with patch.dict(os.environ, {
            "SUPABASE_URL": "https://supabase.test",
            "SUPABASE_ANON_KEY": "test-key",
        }), patch("supabase.create_client", return_value=client) as create_client:
            _auth_client.cache_clear()
            try:
                self.assertIs(_auth_client(), client)
                self.assertIs(_auth_client(), client)
            finally:
                _auth_client.cache_clear()

        create_client.assert_called_once()

    def test_auth_service_exchanges_code_with_flask_pkce_verifier(self):
        exchange = Mock(return_value=SimpleNamespace(user=None, session=None))
        auth_client = SimpleNamespace(
            auth=SimpleNamespace(exchange_code_for_session=exchange)
        )
        with app.test_request_context("/auth/callback"):
            with patch("services.auth_service._auth_client", return_value=auth_client):
                session["pkce_code_verifier"] = "generated-verifier"
                from services.auth_service import exchange_oauth_code

                exchange_oauth_code("oauth-code")

        exchange.assert_called_once_with({
            "auth_code": "oauth-code",
            "code_verifier": "generated-verifier",
        })

    def test_confirmed_email_sign_in_skips_onboarding_for_complete_profile(self):
        auth_response = self.make_auth_response()
        profile = {
            "email": self.email,
            "full_name": "Returning Student",
            "branch": "CSE",
            "semester": 3,
            "academic_year": "4th Year",
            "section": "Section C",
            "onboarding_completed": True,
        }
        with patch("app.sign_in_with_password", return_value=auth_response), \
                patch("app.get_user_profile", return_value=profile) as profile_lookup:
            response = self.client.post(
                "/login",
                data={"email": self.email, "password": "ValidPass1!"},
            )

        profile_lookup.assert_called_once_with(
            self.supabase_user_id,
            "test-token",
            self.email,
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/dashboard")
        with self.client.session_transaction() as browser_session:
            self.assertEqual(browser_session["email"], self.email)
            self.assertEqual(browser_session["full_name"], "Returning Student")
            self.assertEqual(browser_session["user_id"], self.supabase_user_id)
            self.assertEqual(browser_session["branch"], "CSE")
            self.assertEqual(
                set(browser_session) - {"_permanent"},
                {
                    "user_id",
                    "email",
                    "full_name",
                    "branch",
                    "semester",
                    "section",
                    "onboarding_complete",
                },
            )
        auth_cookie = next(
            value
            for value in response.headers.getlist("Set-Cookie")
            if value.startswith("nv_auth=")
        )
        self.assertIn("HttpOnly", auth_cookie)
        self.assertIn("SameSite=Lax", auth_cookie)
        self.assertIn("Path=/", auth_cookie)
        self.assertIn("Max-Age=604800", auth_cookie)
        auth_payload = URLSafeTimedSerializer(app.config["SECRET_KEY"]).loads(
            auth_cookie.split(";", 1)[0].split("=", 1)[1]
        )
        self.assertEqual(
            auth_payload,
            {
                "uid": self.supabase_user_id,
                "email": self.email,
                "name": "Returning Student",
                "branch": "CSE",
                "semester": 3,
                "section": "Section C",
                "onboarding_complete": True,
            },
        )
        flask_cookie = next(
            value
            for value in response.headers.getlist("Set-Cookie")
            if value.startswith(f'{app.config["SESSION_COOKIE_NAME"]}=')
        )
        self.assertLess(
            len(flask_cookie.split(";", 1)[0].split("=", 1)[1]),
            400,
        )
        self.client.delete_cookie(app.config["SESSION_COOKIE_NAME"])
        with patch("app.get_top_contributors", return_value=[]):
            recovered = self.client.get("/dashboard")
        self.assertEqual(recovered.status_code, 200)
        with self.client.session_transaction() as browser_session:
            self.assertEqual(browser_session["user_id"], self.supabase_user_id)
            self.assertEqual(browser_session["branch"], "CSE")
            self.assertEqual(browser_session["semester"], 3)
            self.assertEqual(browser_session["section"], "Section C")
            self.assertTrue(browser_session["onboarding_complete"])

    def create_local_user(self):
        with app.app_context():
            user = User(
                full_name="Returning Student",
                email=self.email,
                password_hash="not-used",
                auth_user_id=self.supabase_user_id,
            )
            db.session.add(user)
            db.session.commit()

    def test_protected_dashboard_uses_signed_session_without_supabase_lookup(self):
        self.create_local_user()
        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = self.supabase_user_id
            browser_session["email"] = self.email
            browser_session["full_name"] = "Returning Student"
            browser_session["branch"] = "CSE"
            browser_session["logged_in"] = True
            browser_session.permanent = True

        with patch(
            "app.get_user_profile",
            side_effect=RuntimeError("Supabase is unavailable"),
        ) as get_profile, \
                patch("app.get_top_contributors", return_value=[]):
            response = self.client.get("/dashboard")

        self.assertEqual(response.status_code, 200)
        get_profile.assert_not_called()
        with self.client.session_transaction() as browser_session:
            self.assertEqual(browser_session["user_id"], self.supabase_user_id)
            self.assertEqual(browser_session["branch"], "CSE")

    def test_protected_dashboard_recovers_from_signed_identity_cookies(self):
        self.create_local_user()
        for cookie_name, value in (
            ("nv_uid", self.supabase_user_id),
            ("nv_email", self.email),
            ("nv_name", "Returning Student"),
        ):
            cookie_value = URLSafeTimedSerializer(
                app.config["SECRET_KEY"],
                salt=f"notevault-{cookie_name}",
            ).dumps(value)
            self.client.set_cookie(cookie_name, cookie_value)

        with patch(
            "app.get_user_profile",
            side_effect=RuntimeError("Supabase is unavailable"),
        ) as get_profile, \
                patch("app.get_top_contributors", return_value=[]):
            response = self.client.get("/dashboard")

        self.assertEqual(response.status_code, 200)
        get_profile.assert_not_called()
        with self.client.session_transaction() as browser_session:
            self.assertEqual(browser_session["user_id"], self.supabase_user_id)
            self.assertEqual(browser_session["email"], self.email)
            self.assertIsNone(browser_session.get("logged_in"))

    def test_protected_dashboard_rejects_an_invalid_nv_auth_cookie(self):
        self.client.set_cookie("nv_auth", "tampered-cookie")

        response = self.client.get("/dashboard")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/login?next=/dashboard")

    def test_protected_route_sends_pending_session_to_onboarding(self):
        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = self.supabase_user_id
            browser_session["email"] = self.email
            browser_session["full_name"] = "New Student"

        response = self.client.get("/dashboard")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/onboarding")

    def test_onboarding_rejects_unverified_form_identity(self):
        with patch("app.save_user_profile") as save_profile:
            response = self.client.post(
                "/onboarding",
                data={
                    "user_id": self.supabase_user_id,
                    "email": self.email,
                    "full_name": "New Student",
                    "branch": "CSE",
                    "semester": "2",
                    "section": "Section B",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/login")
        save_profile.assert_not_called()

    def test_academic_year_is_derived_from_semester(self):
        from services.auth_service import academic_year_for_semester

        self.assertEqual(
            [
                academic_year_for_semester(f"Sem {semester}")
                for semester in range(1, 9)
            ],
            [
                "1st Year",
                "1st Year",
                "2nd Year",
                "2nd Year",
                "3rd Year",
                "3rd Year",
                "4th Year",
                "4th Year",
            ],
        )

    def test_auth_service_derives_year_before_saving_profile(self):
        from services.auth_service import save_user_profile

        execute = Mock(return_value=SimpleNamespace(data=[]))
        upsert = Mock(return_value=SimpleNamespace(execute=execute))
        table = SimpleNamespace(upsert=upsert)
        client = Mock()
        client.table.return_value = table
        profile = {
            "user_id": self.supabase_user_id,
            "email": self.email,
            "full_name": "New Student",
            "branch": "CSE",
            "semester": 7,
            "academic_year": "1st Year",
            "section": "Section D",
            "onboarding_completed": True,
        }

        with patch("services.auth_service._profile_admin_client", return_value=None), \
                patch(
                    "services.auth_service._authenticated_profile_client",
                    return_value=client,
                ):
            save_user_profile(profile, "test-token")

        saved_profile = upsert.call_args.args[0]
        self.assertEqual(saved_profile["academic_year"], "4th Year")
        self.assertEqual(saved_profile["section"], "Section D")
        self.assertEqual(upsert.call_args.kwargs["on_conflict"], "user_id")

    def test_auth_service_saves_profile_with_service_role_without_user_token(self):
        from services.auth_service import save_user_profile

        execute = Mock(return_value=SimpleNamespace(data=[]))
        upsert = Mock(return_value=SimpleNamespace(execute=execute))
        table = SimpleNamespace(upsert=upsert)
        client = Mock()
        client.table.return_value = table
        profile = {
            "user_id": self.supabase_user_id,
            "email": self.email,
            "full_name": "New Student",
            "branch": "CSE",
            "semester": 2,
            "section": "Section B",
            "onboarding_completed": True,
        }

        with patch("services.auth_service._profile_write_client", return_value=client):
            save_user_profile(profile, None)

        self.assertEqual(upsert.call_args.args[0]["user_id"], self.supabase_user_id)
        self.assertEqual(upsert.call_args.kwargs["on_conflict"], "user_id")

    def test_auth_service_profile_writer_falls_back_to_supabase_key(self):
        from services.auth_service import _profile_write_client

        with patch.dict(os.environ, {
            "SUPABASE_URL": "https://supabase.test",
            "SUPABASE_SERVICE_ROLE_KEY": "",
            "SUPABASE_KEY": "fallback-key",
            "SUPABASE_ANON_KEY": "",
        }), patch("supabase.create_client", return_value=Mock()) as create_client:
            _profile_write_client()

        self.assertEqual(
            create_client.call_args.args[:2],
            ("https://supabase.test", "fallback-key"),
        )

    def test_profile_lookup_failure_does_not_send_returning_user_to_onboarding(self):
        auth_response = self.make_auth_response()
        with patch("app.sign_in_with_password", return_value=auth_response), \
                patch("app.get_user_profile", side_effect=RuntimeError("profile lookup failed")):
            with self.assertLogs("app", level="ERROR"):
                response = self.client.post(
                    "/login",
                    data={"email": self.email, "password": "ValidPass1!"},
                )

        self.assertEqual(response.status_code, 503)
        self.assertNotIn("/onboarding", response.headers.get("Location", ""))

    def test_completed_legacy_profile_without_section_skips_onboarding(self):
        auth_response = self.make_auth_response()
        profile = {
            "full_name": "Returning Student",
            "branch": "CSE",
            "semester": 3,
            "academic_year": "2nd Year",
            "onboarding_completed": True,
        }
        with patch("app.sign_in_with_password", return_value=auth_response), \
                patch("app.get_user_profile", return_value=profile), \
                patch("app.get_auth_access_token", return_value="test-token"):
            response = self.client.post(
                "/login",
                data={"email": self.email, "password": "ValidPass1!"},
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/dashboard")

    def test_onboarding_get_redirects_when_profile_branch_and_semester_exist(self):
        profile = {
            "email": self.email,
            "full_name": "Returning Student",
            "branch": "CSE",
            "semester": 3,
            "section": "Section B",
        }
        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = self.supabase_user_id
            browser_session["email"] = self.email
            browser_session["full_name"] = "Returning Student"

        with patch("app.pending_auth_session_id", return_value=None), \
                patch("app.get_user_profile", return_value=profile) as profile_lookup:
            response = self.client.get("/onboarding")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/dashboard")
        profile_lookup.assert_called_once_with(
            self.supabase_user_id,
            None,
            self.email,
        )
        with self.client.session_transaction() as browser_session:
            self.assertEqual(browser_session["user_id"], self.supabase_user_id)
            self.assertEqual(browser_session["full_name"], "Returning Student")
            self.assertEqual(browser_session["branch"], "CSE")
            self.assertEqual(browser_session["semester"], 3)
            self.assertEqual(browser_session["section"], "Section B")
            self.assertTrue(browser_session["onboarding_complete"])

    def test_unconfirmed_email_is_rejected_with_verification_message(self):
        with patch(
            "app.sign_in_with_password",
            side_effect=RuntimeError("Email not confirmed"),
        ):
            response = self.client.post(
                "/login",
                data={"email": self.email, "password": "ValidPass1!"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Email not confirmed", response.data)

    def test_google_callback_accepts_google_identity_and_requires_onboarding(self):
        auth_response = self.make_auth_response(confirmed=False)
        self.client.set_cookie("nv_pkce", "the-generated-verifier")
        with patch("app.exchange_oauth_code", return_value=auth_response) as exchange_oauth, \
                patch("app.get_user_profile", return_value=None), \
                patch("app.get_auth_access_token", return_value="test-token"), \
                patch("app.get_user_from_access_token", return_value=auth_response):
            response = self.client.get("/auth/callback?code=oauth-code")
            with self.client.session_transaction() as browser_session:
                self.assertEqual(browser_session["user_id"], self.supabase_user_id)
                self.assertEqual(browser_session["email"], self.email)
                self.assertEqual(browser_session["full_name"], "New Student")
                self.assertTrue(browser_session.permanent)
                self.assertNotIn("access_token", browser_session)
                self.assertNotIn("refresh_token", browser_session)
            session_cookie = next(
                value
                for value in response.headers.getlist("Set-Cookie")
                if value.startswith(f'{app.config["SESSION_COOKIE_NAME"]}=')
            )
            cookie_value = session_cookie.split(";", 1)[0].split("=", 1)[1]
            self.assertLess(len(cookie_value), 500)
            self.client.delete_cookie(app.config["SESSION_COOKIE_NAME"])
            page = self.client.get("/onboarding")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/onboarding")
        exchange_oauth.assert_called_once_with(
            "oauth-code",
            code_verifier="the-generated-verifier",
        )
        self.assertTrue(
            any(
                value.startswith("nv_pkce=;")
                for value in response.headers.getlist("Set-Cookie")
            )
        )
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Complete your profile", page.data)
        self.assertNotIn(b'name="academic_year"', page.data)
        self.assertIn(b'name="section"', page.data)
        self.assertIn(b"Section D", page.data)

    def test_google_callback_sends_existing_email_profile_to_dashboard(self):
        auth_response = self.make_auth_response(confirmed=False)
        profile = {
            "email": self.email,
            "full_name": "Returning Student",
            "branch": "CSE",
            "semester": 3,
            "section": "Section C",
        }
        with patch(
            "app.exchange_oauth_code",
            return_value=auth_response,
        ), patch("app.get_user_profile", return_value=profile):
            response = self.client.get("/auth/callback?code=oauth-code")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/dashboard")
        with self.client.session_transaction() as browser_session:
            self.assertEqual(browser_session["user_id"], self.supabase_user_id)
            self.assertEqual(browser_session["semester"], 3)
            self.assertEqual(browser_session["section"], "Section C")
            self.assertTrue(browser_session["onboarding_complete"])

    def test_fragment_token_callback_fallback_completes_login(self):
        auth_response = self.make_auth_response(confirmed=False)
        access_token = "access-token-" + "a" * 3000
        refresh_token = "refresh-token-" + "r" * 3000
        with self.client.session_transaction() as browser_session:
            browser_session["google_oauth_pending"] = True
        with patch("app.get_user_from_access_token", return_value=auth_response), \
                patch("app.get_user_profile", return_value=None):
            response = self.client.post(
                "/auth/callback",
                json={
                    "access_token": access_token,
                    "refresh_token": refresh_token,
                    "expires_in": "3600",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/onboarding")
        session_cookie = next(
            value
            for value in response.headers.getlist("Set-Cookie")
            if value.startswith(f'{app.config["SESSION_COOKIE_NAME"]}=')
        )
        self.assertLess(len(session_cookie), 1024)
        self.assertNotIn(access_token, session_cookie)
        self.assertNotIn(refresh_token, session_cookie)
        cookie_value = session_cookie.split(";", 1)[0].split("=", 1)[1]
        cookie_session = app.session_interface.get_signing_serializer(app).loads(
            cookie_value
        )
        self.assertEqual(
            set(cookie_session) - {"_permanent"},
            {"user_id", "email", "full_name"},
        )
        response_cookies = response.headers.getlist("Set-Cookie")
        self.assertLess(sum(map(len, response_cookies)), 2048)
        for cookie_name, expected_value in (
            ("nv_uid", self.supabase_user_id),
            ("nv_email", self.email),
            ("nv_name", "New Student"),
        ):
            cookie_header = next(
                value
                for value in response_cookies
                if value.startswith(f"{cookie_name}=")
            )
            cookie_value = cookie_header.split(";", 1)[0].split("=", 1)[1]
            verified_value = URLSafeTimedSerializer(
                app.config["SECRET_KEY"],
                salt=f"notevault-{cookie_name}",
            ).loads(cookie_value)
            self.assertEqual(verified_value, expected_value)

    def test_callback_flashes_the_specific_oauth_error(self):
        with self.client.session_transaction() as browser_session:
            browser_session["pkce_code_verifier"] = "verifier"
        with patch(
            "app.exchange_oauth_code",
            side_effect=RuntimeError("OAuth provider rejected the code"),
        ):
            response = self.client.get(
                "/auth/callback?code=broken",
                follow_redirects=True,
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"OAuth provider rejected the code", response.data)
        self.assertIn(b'class="alert error"', response.data)

    def test_email_login_flashes_the_specific_auth_error(self):
        with patch(
            "app.sign_in_with_password",
            side_effect=RuntimeError("Supabase returned invalid_grant"),
        ):
            response = self.client.post(
                "/login",
                data={"email": self.email, "password": "ValidPass1!"},
            )

        self.assertIn(b"Supabase returned invalid_grant", response.data)

    def test_onboarding_saves_profile_and_creates_local_user(self):
        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = self.supabase_user_id
            browser_session["email"] = self.email
            browser_session["full_name"] = "New Student"
            browser_session["avatar_url"] = ""

        with patch("app.get_user_profile", return_value=None), \
                patch("app.get_auth_access_token", return_value="test-token"), \
                patch("app.pending_auth_session_id", return_value="test-session"), \
                patch("app.save_user_profile") as save_profile, \
                patch(
                    "app.get_user_from_access_token",
                    side_effect=RuntimeError("Supabase access token expired"),
                ) as get_user:
            response = self.client.post(
                "/onboarding",
                data={
                    "full_name": "New Student",
                    "branch": "CSE",
                    "semester": "2",
                    "section": "Section B",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/dashboard")
        get_user.assert_not_called()
        saved = save_profile.call_args.args[0]
        self.assertEqual(saved["user_id"], self.supabase_user_id)
        self.assertEqual(saved["semester"], 2)
        self.assertEqual(saved["academic_year"], "1st Year")
        self.assertEqual(saved["section"], "Section B")
        self.assertTrue(saved["onboarding_completed"])
        with self.client.session_transaction() as browser_session:
            self.assertEqual(browser_session["email"], self.email)
            self.assertEqual(browser_session["full_name"], "New Student")
            self.assertEqual(browser_session["user_id"], self.supabase_user_id)
            self.assertEqual(browser_session["branch"], "CSE")
        with app.app_context():
            user = User.query.filter_by(email=self.email).one()
            self.assertEqual(user.auth_user_id, self.supabase_user_id)
            self.assertEqual(user.academic_year, "1st Year")

    def test_onboarding_post_restores_signed_session_when_cookie_is_missing(self):
        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = self.supabase_user_id
            browser_session["email"] = self.email
            browser_session["full_name"] = "New Student"
            browser_session["avatar_url"] = ""
            browser_session.permanent = True

        with patch("app.get_user_profile", return_value=None), \
                patch("app.get_auth_access_token", return_value="test-token"), \
                patch("app.pending_auth_session_id", return_value="test-session"):
            page = self.client.get("/onboarding")

        self.assertIn(
            f'name="user_id" value="{self.supabase_user_id}"'.encode(),
            page.data,
        )
        self.assertIn(
            f'name="email" value="{self.email}"'.encode(),
            page.data,
        )
        match = re.search(
            rb'name="onboarding_session_token"\s+value="([^"]+)"',
            page.data,
        )
        self.assertIsNotNone(match)
        self.client.delete_cookie(app.config["SESSION_COOKIE_NAME"])
        auth_user = SimpleNamespace(id=self.supabase_user_id, email=self.email)

        with patch("app.get_auth_access_token", return_value="test-token"), \
                patch(
                    "app.get_user_from_access_token",
                    return_value=SimpleNamespace(user=auth_user),
                ), \
                patch("app.pending_auth_session_id", return_value="test-session"), \
                patch("app.get_user_profile", return_value=None), \
                patch("app.save_user_profile"), \
                patch("app.delete_auth_session"):
            response = self.client.post(
                "/onboarding",
                data={
                    "user_id": self.supabase_user_id,
                    "email": self.email,
                    "onboarding_session_token": match.group(1).decode(),
                    "full_name": "New Student",
                    "branch": "CSE",
                    "semester": "2",
                    "section": "Section B",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/dashboard")

    @patch.dict(os.environ, {"SUPABASE_SERVICE_ROLE_KEY": "test-service-key"})
    def test_onboarding_uses_signed_identity_if_server_token_record_is_missing(self):
        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = self.supabase_user_id
            browser_session["email"] = self.email
            browser_session["full_name"] = "New Student"
            browser_session["avatar_url"] = ""

        with patch(
            "app.get_auth_access_token",
            side_effect=ValueError("The stored Supabase auth record was not found."),
        ) as get_access_token, patch(
            "app.pending_auth_session_id", return_value=None
        ), patch("app.get_user_profile", return_value=None) as profile_lookup:
            page = self.client.get("/onboarding")
            get_access_token.assert_not_called()
            profile_lookup.assert_called_once_with(
                self.supabase_user_id,
                None,
                self.email,
            )

        self.assertEqual(page.status_code, 200)
        self.assertIn(
            f'name="user_id" value="{self.supabase_user_id}"'.encode(),
            page.data,
        )
        self.assertIn(
            f'name="email" value="{self.email}"'.encode(),
            page.data,
        )
        match = re.search(
            rb'name="onboarding_session_token"\s+value="([^"]+)"',
            page.data,
        )
        self.assertIsNotNone(match)
        self.client.delete_cookie(app.config["SESSION_COOKIE_NAME"])

        with patch(
            "app.get_auth_access_token",
            side_effect=ValueError("The stored Supabase auth record was not found."),
        ), patch("app.pending_auth_session_id", return_value=None), \
                patch("app.get_user_profile", return_value=None), \
                patch("app.save_user_profile"), \
                patch("app.delete_auth_session"):
            response = self.client.post(
                "/onboarding",
                data={
                    "user_id": self.supabase_user_id,
                    "email": self.email,
                    "onboarding_session_token": match.group(1).decode(),
                    "full_name": "New Student",
                    "branch": "CSE",
                    "semester": "2",
                    "section": "Section B",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/dashboard")

    def test_onboarding_rejects_invalid_section(self):
        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = self.supabase_user_id
            browser_session["email"] = self.email
            browser_session["full_name"] = "New Student"
            browser_session["avatar_url"] = ""

        with patch("app.get_user_profile", return_value=None), \
                patch("app.get_auth_access_token", return_value="test-token"), \
                patch("app.pending_auth_session_id", return_value="test-session"), \
                patch("app.save_user_profile") as save_profile:
            response = self.client.post(
                "/onboarding",
                data={
                    "full_name": "New Student",
                    "branch": "CSE",
                    "semester": "2",
                    "section": "Section E",
                },
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn(b'name="section"', response.data)
        save_profile.assert_not_called()


if __name__ == "__main__":
    unittest.main()
