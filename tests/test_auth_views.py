import unittest

import app as app_module


class AuthViewTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()

    def test_home_navigation_marks_the_active_page(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertRegex(html, r'<a href="/"\s+aria-current="page">Home</a>')
        self.assertIn('name="branch"', html)
        self.assertIn('name="semester"', html)
        self.assertIn('name="subject"', html)
        self.assertIn('name="note_type"', html)
        self.assertIn('value="all">All branches', html)
        self.assertIn("Browse Notes", html)
        self.assertNotIn('type="search"', html)
        self.assertIn('data-mascot-preview', html)
        self.assertIn('data-mascot-choice="girl"', html)

    def test_home_mascot_defaults_to_logged_in_gender(self):
        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = "supabase-user"
            browser_session["email"] = "student@example.com"
            browser_session["gender"] = "girl"

        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('data-gender="girl"', html)
        girl_figure = html.split('<g data-mascot-figure="girl"', 1)[1].split(">", 1)[0]
        boy_figure = html.split('<g data-mascot-figure="boy"', 1)[1].split(">", 1)[0]
        self.assertNotIn("hidden", girl_figure)
        self.assertIn("hidden", boy_figure)

    def test_login_view_preserves_signin_and_oauth_controls(self):
        response = self.client.get("/login")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Welcome Back", html)
        self.assertIn("Sign in to continue your learning journey.", html)
        self.assertIn('action="/login"', html)
        self.assertIn('name="email"', html)
        self.assertIn('name="password"', html)
        self.assertIn('class="password-visibility-toggle"', html)
        self.assertIn('href="/auth/google"', html)
        self.assertIn('href="/signup"', html)
        self.assertIn('data-mascot-preview', html)

    def test_signup_view_preserves_registration_fields_and_validation_hooks(self):
        response = self.client.get("/signup")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Create Your Account", html)
        self.assertIn("Join the NoteVault academic community.", html)
        self.assertIn('action="/signup"', html)
        self.assertIn("data-signup-form", html)
        self.assertIn('name="email"', html)
        self.assertIn('name="password"', html)
        self.assertIn('name="confirm_password"', html)
        for rule in ("length", "uppercase", "number", "special"):
            self.assertIn(f'data-password-rule="{rule}"', html)
        self.assertIn("data-confirm-password", html)
        self.assertIn('name="gender"', html)
        self.assertIn('data-gender-choice="boy"', html)
        self.assertIn('data-gender-choice="girl"', html)
        self.assertIn('href="/auth/google"', html)
