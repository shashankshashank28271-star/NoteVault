import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import app as app_module
from services import auth_service


USER_ID = "123e4567-e89b-12d3-a456-426614174000"


class SettingsRouteTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()
        self.user = SimpleNamespace(
            id=42,
            auth_user_id=USER_ID,
            full_name="Ada Lovelace",
            email="ada@example.com",
            branch_code="CE",
            semester=3,
            role="student",
            gender="boy",
        )
        self.profile = {
            "user_id": USER_ID,
            "email": "ada@example.com",
            "full_name": "Ada Lovelace",
            "branch": "CE",
            "semester": 3,
            "section": "Section A",
            "avatar_url": "https://example.test/ada.png",
            "gender": "boy",
            "onboarding_completed": True,
        }
        with self.client.session_transaction() as browser_session:
            browser_session.update(
                {
                    "user_id": USER_ID,
                    "email": "ada@example.com",
                    "local_user_id": 42,
                    "full_name": "Ada Lovelace",
                    "branch": "CE",
                    "semester": 3,
                    "section": "Section A",
                    "device_session_token": "current-device-token",
                    "active_device_info": "Chrome on Windows",
                    "last_login_at": "2026-12-19T10:00:00+00:00",
                }
            )

    def test_settings_displays_profile_security_and_avatar_editor(self):
        active_session = {
            "active_session_token": "current-device-token",
            "active_device_info": "Chrome on Windows",
            "last_login_at": "2026-12-19T10:00:00+00:00",
        }
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=self.user),
                patch.object(app_module, "get_user_profile", return_value=self.profile),
                patch.object(app_module, "get_active_session_info", return_value=active_session),
            ):
                response = self.client.get("/settings")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        for expected in (
            "Profile &amp; Photo",
            "Full Name",
            "Branch",
            "Semester",
            "Section",
            "Save Changes",
            "Active Device &amp; Security",
            "Chrome on Windows",
            "Single-Device Lock Active",
            "1 account = 1 active device",
            "Log Out",
            "Preferences",
            'data-theme-toggle',
            'data-motion-toggle',
            'data-motion-status',
            "Reduce motion",
            "Danger Zone",
            "Hold to Delete Account",
            "btn-hold-confirm",
            'id="avatarChangeButton"',
            'id="avatarCropModal"',
            "profile_avatar.js",
            "settings.js",
        ):
            self.assertIn(expected, html)
        self.assertIn('name="full_name"', html)
        self.assertIn('name="branch"', html)
        self.assertIn('name="semester"', html)
        self.assertIn('name="section"', html)
        self.assertIn('title="Settings" aria-label="Settings"', html)
        self.assertIn('href="/settings"', html)
        self.assertIn('localStorage.getItem("notevault_motion")', html)
        self.assertIn('width="20" height="20" viewBox="0 0 24 24" fill="none"', html)
        self.assertIn('<circle cx="12" cy="12" r="3"/>', html)
        self.assertIn('stroke-width="1.8" stroke-linecap="round"', html)
        navbar = html.split('<nav class="navbar">', 1)[1].split("</nav>", 1)[0]
        drawer = html.split('<aside id="mobileMenuDrawer"', 1)[1].split("</aside>", 1)[0]
        self.assertNotIn('href="/logout"', navbar)
        self.assertNotIn("logout-nav-link", html)
        self.assertIn('class="mobile-menu-logout-wrap"', drawer)
        self.assertIn('class="mobile-menu-logout" href="/logout">Logout', drawer)
        self.assertNotIn('name="gender"', html)
        self.assertNotIn("Boy", html)
        self.assertNotIn("Girl", html)

    def test_teacher_settings_show_designation_and_optional_branch(self):
        teacher = SimpleNamespace(
            id=42,
            auth_user_id=USER_ID,
            full_name="Ada Faculty",
            email="ada@example.com",
            branch_code="",
            semester=3,
            role="teacher",
            designation="Professor",
        )
        profile = dict(
            self.profile,
            full_name="Ada Faculty",
            branch=None,
            semester=3,
            section=None,
            role="teacher",
            designation="Professor",
        )
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=teacher),
                patch.object(app_module, "get_user_profile", return_value=profile),
                patch.object(
                    app_module,
                    "get_active_session_info",
                    return_value={"active_session_token": "current-device-token"},
                ),
            ):
                response = self.client.get("/settings")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Faculty / Teacher", html)
        self.assertIn('name="designation"', html)
        self.assertIn("Not set (optional)", html)
        self.assertNotIn('id="settingsSection"', html)
        self.assertNotIn('name="branch" required', html)

    def test_settings_profile_updates_supabase_and_session(self):
        active_session = {"active_session_token": "current-device-token"}
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=self.user),
                patch.object(app_module, "get_user_profile", return_value=self.profile),
                patch.object(app_module, "get_active_session_info", return_value=active_session),
                patch.object(app_module, "save_user_profile") as save_profile,
                patch.object(
                    app_module,
                    "_local_user_from_profile",
                    return_value=self.user,
                ),
            ):
                response = self.client.post(
                    "/settings",
                    data={
                        "full_name": "Ada Byron",
                        "branch": "CSE",
                        "semester": "4",
                        "section": "Section B",
                    },
                )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/settings")
        saved = save_profile.call_args.args[0]
        self.assertEqual(saved["full_name"], "Ada Byron")
        self.assertEqual(saved["branch"], "CSE")
        self.assertEqual(saved["semester"], 4)
        self.assertEqual(saved["section"], "Section B")
        self.assertEqual(saved["gender"], "boy")
        self.assertEqual(saved["avatar_url"], self.profile["avatar_url"])
        with self.client.session_transaction() as browser_session:
            self.assertEqual(browser_session["full_name"], "Ada Byron")
            self.assertEqual(browser_session["branch"], "CSE")
            self.assertEqual(browser_session["semester"], 4)
            self.assertEqual(browser_session["section"], "Section B")
            self.assertEqual(browser_session["gender"], "boy")
            self.assertEqual(
                browser_session["device_session_token"],
                "current-device-token",
            )

    def test_another_device_session_is_redirected_and_cleared(self):
        with app_module.app.app_context():
            with patch.object(
                app_module,
                "get_active_session_info",
                return_value={"active_session_token": "other-device-token"},
            ):
                response = self.client.get("/notes")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/login")
        with self.client.session_transaction() as browser_session:
            self.assertNotIn("user_id", browser_session)
        login_page = self.client.get("/login")
        self.assertIn(
            b"You were logged out because your account was signed in on another device.",
            login_page.data,
        )

    def test_device_verification_error_fails_closed_without_clearing_session(self):
        with app_module.app.app_context():
            with patch.object(
                app_module,
                "get_active_session_info",
                side_effect=RuntimeError("Supabase unavailable"),
            ):
                response = self.client.get("/notes")

        self.assertEqual(response.status_code, 503)
        self.assertIn(b"could not verify your active device", response.data.lower())
        with self.client.session_transaction() as browser_session:
            self.assertEqual(browser_session["user_id"], USER_ID)

    def test_device_lock_bootstrap_error_fails_closed(self):
        with self.client.session_transaction() as browser_session:
            browser_session.pop("device_session_token", None)
        with app_module.app.app_context():
            with (
                patch.object(
                    app_module,
                    "get_active_session_info",
                    return_value={"active_session_token": None},
                ),
                patch.object(app_module, "persist_device_session", return_value=False),
            ):
                response = self.client.get("/notes")

        self.assertEqual(response.status_code, 503)
        with self.client.session_transaction() as browser_session:
            self.assertEqual(browser_session["user_id"], USER_ID)

    def test_missing_session_columns_fall_back_without_failing_settings(self):
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=self.user),
                patch.object(app_module, "get_user_profile", return_value=self.profile),
                patch.object(app_module, "get_active_session_info", return_value=None),
            ):
                response = self.client.get("/settings")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Device locking will activate after the account security migration", response.data)
        self.assertIn(b"Chrome on Windows", response.data)

    def test_missing_supabase_session_columns_are_treated_as_unavailable(self):
        client = Mock()
        execute = client.table.return_value.select.return_value.eq.return_value
        execute.limit.return_value.execute.side_effect = RuntimeError(
            "Could not find the 'active_session_token' column in the schema cache"
        )
        with patch.object(auth_service, "_profile_admin_client", return_value=client):
            active_session = auth_service.get_active_session_info(USER_ID)

        self.assertIsNone(active_session)
        client.table.assert_called_once_with("user_profiles")

    def test_logout_clears_the_current_device_token(self):
        with app_module.app.app_context():
            with (
                patch.object(app_module, "clear_active_session") as clear_session,
                patch.object(app_module, "log_user_activity") as log_activity,
            ):
                response = self.client.get("/logout")

        self.assertEqual(response.status_code, 302)
        clear_session.assert_called_once_with(USER_ID, "current-device-token")
        log_activity.assert_called_once_with(
            {
                "user_id": USER_ID,
                "email": "ada@example.com",
                "full_name": "Ada Lovelace",
                "role": "student",
            },
            "logout",
        )
        with self.client.session_transaction() as browser_session:
            self.assertNotIn("user_id", browser_session)

    def test_account_delete_requires_post_and_removes_supabase_identity(self):
        with app_module.app.app_context():
            with (
                patch.object(app_module, "get_current_user", return_value=self.user),
                patch.object(
                    app_module,
                    "get_active_session_info",
                    return_value={"active_session_token": "current-device-token"},
                ),
                patch.object(app_module, "delete_supabase_user") as delete_user,
                patch.object(app_module.db.session, "get", return_value=None),
                patch.object(app_module.db.session, "query") as query,
                patch.object(app_module.db.session, "commit"),
            ):
                query.return_value.filter_by.return_value.delete.return_value = 0
                response = self.client.post("/settings/delete")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/")
        delete_user.assert_called_once_with(USER_ID)


if __name__ == "__main__":
    unittest.main()
